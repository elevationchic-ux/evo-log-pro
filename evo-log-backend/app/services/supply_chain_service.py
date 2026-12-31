"""Supply chain - vue consolidee et orchestrations transverses.

Le module ne duplique aucune donnee : il LIT les tables metier reelles
(bons de commande acquisition, commandes fournisseur magasin, receptions,
stocks, demandes client CS, missions transport, retours et litiges) et
expose :

- ``pipeline``  : etat de chaque etape de la chaine, compteurs reels ;
- ``kpis``      : indicateurs calcules depuis les colonnes reelles
  (un indicateur non calculable est absent, jamais estime) ;
- ``flux``      : chronologie unifiee des documents (fournisseur ->
  reception -> stock -> demande client -> transport) ;
- ``commandes`` : le seul trou de CRUD comble ici - la commande
  fournisseur manuelle (l'existant n'expose que le reapprovisionnement
  automatique). Prix : fournis explicitement ou repris de la fiche
  stock ; si aucun prix n'existe, la ligne est REFUSEE (jamais 0 invente).
"""
from datetime import date, datetime, timedelta
import math
from typing import Any, Dict, List, Optional

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.tiers import Client, Fournisseur
from app.models.magasin import Stock, Entrepot
from app.models.magasin_avance import (
    CommandeFournisseur, LigneCommandeFournisseur,
    BonReception, RetourClient, LitigeTransporteur, Peremption,
)
from app.models.acquisition import BonCommande, Reception
from app.models.customer_service import DemandeRetrait, DemandeTransport, Nantissement
from app.models.transport import Mission
from app.models.user import User
from app.core.tenant_context import get_current_tenant


class SupplyChainError(Exception):
    pass


def _f(v) -> Optional[float]:
    return float(v) if v is not None else None


def _d(v) -> Optional[str]:
    return v.isoformat() if v else None


def _statuts(rows, champ="statut") -> Dict[str, int]:
    out: Dict[str, int] = {}
    for r in rows:
        s = getattr(r, champ, None) or "inconnu"
        out[s] = out.get(s, 0) + 1
    return out


# ---------------------------------------------------------------------------
# Pipeline : chaque etape expose ses compteurs reels par statut.
# ---------------------------------------------------------------------------

def pipeline(db: Session, *, inclure_nantissements: bool = False) -> Dict[str, Any]:
    bc = db.query(BonCommande).all()
    cf = db.query(CommandeFournisseur).all()
    br = db.query(BonReception).all()
    rec_acq = db.query(Reception).all()
    stocks = db.query(Stock).filter(Stock.is_active == True).all()  # noqa: E712
    nantissements_actifs = (
        db.query(Nantissement).filter(Nantissement.statut == "actif").count()
        if inclure_nantissements else None
    )
    retraits = db.query(DemandeRetrait).all()
    transports = db.query(DemandeTransport).all()
    missions = db.query(Mission).all()
    retours = db.query(RetourClient).all()
    litiges = db.query(LitigeTransporteur).all()
    peremptions = db.query(Peremption).filter(Peremption.statut == "actif").all()

    # Valeur du stock : uniquement la ou le prix est reellement connu.
    valeur_stock = sum(
        float(s.quantite_disponible or 0) * float(s.prix_unitaire)
        for s in stocks if s.prix_unitaire is not None)
    sous_seuil = sum(
        1 for s in stocks
        if s.quantite_minimum is not None
        and float(s.quantite_disponible or 0) < float(s.quantite_minimum))
    sans_prix = sum(1 for s in stocks if s.prix_unitaire is None)

    stock_data: Dict[str, Any] = {
        "lignes_actives": len(stocks),
        "valeur_stock_xaf": round(valeur_stock, 2),
        "articles_sous_seuil": sous_seuil,
        "articles_sans_prix": sans_prix,
        "peremptions_actives": len(peremptions),
    }
    if inclure_nantissements:
        stock_data["nantissements_actifs"] = nantissements_actifs

    return {
        "achats": {
            "bons_commande": _statuts(bc),
            "commandes_fournisseur": _statuts(cf),
            "montant_commandes_en_cours_xaf": round(sum(
                float(c.montant_total or 0) for c in cf
                if c.statut == "en_cours"), 2),
        },
        "receptions": {
            "bons_reception_magasin": _statuts(br),
            "receptions_acquisition": _statuts(rec_acq),
        },
        "stock": stock_data,
        "demandes_clients": {
            "retraits": _statuts(retraits),
            "transports": _statuts(transports),
        },
        "transport": {"missions": _statuts(missions)},
        "apres_vente": {
            "retours_clients": _statuts(retours),
            "litiges_transporteur": _statuts(litiges),
        },
    }


# ---------------------------------------------------------------------------
# KPIs calcules - chaque indicateur declare sa source ; absent si
# les donnees ne permettent pas un calcul honnete.
# ---------------------------------------------------------------------------

def kpis(db: Session) -> Dict[str, Any]:
    today = date.today()

    stocks = db.query(Stock).filter(Stock.is_active == True).all()  # noqa: E712
    valorises = [s for s in stocks if s.prix_unitaire is not None]
    valeur = sum(float(s.quantite_disponible or 0) * float(s.prix_unitaire)
                 for s in valorises)

    cf = db.query(CommandeFournisseur).all()
    en_retard = [c for c in cf
                 if c.statut == "en_cours"
                 and c.date_livraison_prevue is not None
                 and c.date_livraison_prevue < today]

    # Delai moyen de reception : receptions magasin rattachees a une
    # commande, sur les dates reelles uniquement.
    lignes = db.query(LigneCommandeFournisseur).filter(
        LigneCommandeFournisseur.statut == "recu",
        LigneCommandeFournisseur.date_reception.isnot(None),
        LigneCommandeFournisseur.commande_id.isnot(None)).all()
    delais = []
    for l in lignes:
        cmd = db.query(CommandeFournisseur).filter(
            CommandeFournisseur.id == l.commande_id).first()
        if cmd and cmd.date_commande and l.date_reception:
            delais.append((l.date_reception - cmd.date_commande).days)
    delai_moyen = round(sum(delais) / len(delais), 1) if delais else None

    retraits = db.query(DemandeRetrait).all()
    clotures = [r for r in retraits if r.statut in
                ("executee", "rejetee", "annulee")]
    taux_service = (round(
        sum(1 for r in retraits if r.statut == "executee")
        / len(clotures) * 100, 1) if clotures else None)

    transports = db.query(DemandeTransport).all()
    t_clotures = [t for t in transports if t.statut in
                  ("confirmee", "refusee", "annulee")]
    taux_qualification = (round(
        sum(1 for t in transports if t.statut == "confirmee")
        / len(t_clotures) * 100, 1) if t_clotures else None)

    missions = db.query(Mission).all()
    m_clotures = [m for m in missions
                  if getattr(m.statut, "value", m.statut) in
                  ("terminee", "annulee")]
    taux_missions = (round(
        sum(1 for m in missions
            if getattr(m.statut, "value", m.statut) == "terminee")
        / len(m_clotures) * 100, 1) if m_clotures else None)

    return {
        "valeur_stock_xaf": round(valeur, 2),
        "articles_avec_prix": len(valorises),
        "articles_sans_prix": len(stocks) - len(valorises),
        "commandes_fournisseur_en_retard": len(en_retard),
        "delai_moyen_reception_jours": delai_moyen,
        "taux_service_retraits_pct": taux_service,
        "taux_qualification_transports_pct": taux_qualification,
        "taux_missions_terminees_pct": taux_missions,
        "perimetre": "données réelles uniquement ; null = non calculable",
    }


# ---------------------------------------------------------------------------
# Flux : chronologie unifiee des documents de la chaine.
# ---------------------------------------------------------------------------

def flux(
    db: Session,
    *,
    client_id: Optional[int] = None,
    fournisseur_id: Optional[int] = None,
    jours: int = 90,
    limite: int = 300,
    inclure_nantissements: bool = False,
) -> List[Dict[str, Any]]:
    """Fusionne les evenements documents, tries par date reelle.

    Chaque entree : {type, reference, date, statut, libelle, lien_id}.
    Les filtres client/fournisseur ne s'appliquent qu'aux documents qui
    portent la cle etrangere correspondante ; les autres restent visibles
    (ils font partie de la meme chaine).
    """
    since = datetime.utcnow() - timedelta(days=jours)
    items: List[Dict[str, Any]] = []

    q_cf = db.query(CommandeFournisseur).filter(
        CommandeFournisseur.created_at >= since)
    if fournisseur_id:
        q_cf = q_cf.filter(CommandeFournisseur.fournisseur_id == fournisseur_id)
    for c in q_cf.order_by(CommandeFournisseur.created_at.desc()).limit(limite).all():
        items.append({
            "type": "commande_fournisseur",
            "reference": c.numero_commande,
            "date": _d(c.date_commande or c.created_at),
            "statut": c.statut,
            "libelle": f"Commande fournisseur #{c.fournisseur_id}",
            "lien_id": c.id,
            "fournisseur_id": c.fournisseur_id,
        })

    q_bc = db.query(BonCommande).filter(BonCommande.created_at >= since)
    if fournisseur_id:
        q_bc = q_bc.filter(BonCommande.fournisseur_id == fournisseur_id)
    for b in q_bc.order_by(BonCommande.created_at.desc()).limit(limite).all():
        items.append({
            "type": "bon_commande",
            "reference": b.numero_bc,
            "date": _d(b.date_creation or b.created_at),
            "statut": b.statut,
            "libelle": f"Bon de commande {b.numero_bc}",
            "lien_id": b.id,
            "fournisseur_id": b.fournisseur_id,
        })

    for r in (db.query(BonReception)
              .filter(BonReception.created_at >= since)
              .order_by(BonReception.created_at.desc()).limit(limite).all()):
        if fournisseur_id and r.fournisseur_id != fournisseur_id:
            continue
        items.append({
            "type": "reception",
            "reference": r.numero_bon,
            "date": _d(r.date_reception or r.created_at),
            "statut": r.statut,
            "libelle": f"Réception {r.numero_bon}",
            "lien_id": r.id,
            "fournisseur_id": r.fournisseur_id,
        })

    q_dr = db.query(DemandeRetrait).filter(
        DemandeRetrait.date_demande >= since)
    if client_id:
        q_dr = q_dr.filter(DemandeRetrait.client_id == client_id)
    for d in q_dr.order_by(DemandeRetrait.date_demande.desc()).limit(limite).all():
        items.append({
            "type": "demande_retrait",
            "reference": d.reference,
            "date": _d(d.date_demande),
            "statut": d.statut,
            "libelle": f"Retrait {d.reference}"
                       + (f" - {d.article.code}" if d.article else ""),
            "lien_id": d.id,
            "client_id": d.client_id,
        })

    q_dt = db.query(DemandeTransport).filter(
        DemandeTransport.date_demande >= since)
    if client_id:
        q_dt = q_dt.filter(DemandeTransport.client_id == client_id)
    for t in q_dt.order_by(DemandeTransport.date_demande.desc()).limit(limite).all():
        items.append({
            "type": "demande_transport",
            "reference": t.reference,
            "date": _d(t.date_demande),
            "statut": t.statut,
            "libelle": f"Transport {t.reference}",
            "lien_id": t.id,
            "client_id": t.client_id,
        })

    q_m = db.query(Mission).filter(Mission.created_at >= since)
    if client_id:
        q_m = q_m.filter(Mission.client_id == client_id)
    for m in q_m.order_by(Mission.created_at.desc()).limit(limite).all():
        items.append({
            "type": "mission",
            "reference": m.reference,
            "date": _d(m.date_debut_reelle or m.created_at),
            "statut": getattr(m.statut, "value", m.statut),
            "libelle": f"Mission {m.reference}",
            "lien_id": m.id,
            "client_id": m.client_id,
        })

    if inclure_nantissements:
        q_n = db.query(Nantissement).filter(Nantissement.created_at >= since)
        if client_id:
            q_n = q_n.filter(Nantissement.client_id == client_id)
        for n in q_n.order_by(Nantissement.created_at.desc()).limit(limite).all():
            items.append({
                "type": "nantissement",
                "reference": n.reference,
                "date": _d(n.date_nantissement or n.created_at),
                "statut": n.statut,
                "libelle": (
                    f"Nantissement {n.code_article} - "
                    f"{float(n.quantite_nantie or 0):g} {n.unite or ''}"
                    + (f" - {n.financier}" if n.financier else "")
                ),
                "lien_id": n.id,
                "client_id": n.client_id,
            })

    items.sort(key=lambda x: x["date"] or "", reverse=True)
    return items[:limite]


# ---------------------------------------------------------------------------
# Commandes fournisseur : CRUD manuel (comble le trou - seul le
# reapprovisionnement automatique existait).
# ---------------------------------------------------------------------------

def _lignes_to_dict(db: Session, commande: CommandeFournisseur) -> List[Dict[str, Any]]:
    out = []
    for l in (commande.lignes_commande or []):
        s = l.stock
        out.append({
            "id": l.id,
            "stock_id": l.stock_id,
            "code_article": getattr(s, "code_article", None),
            "designation": getattr(s, "designation", None),
            "quantite_commandee": _f(l.quantite_commandee),
            "quantite_recue": _f(l.quantite_recue),
            "prix_unitaire": _f(l.prix_unitaire),
            "prix_total": _f(l.prix_total),
            "statut": l.statut,
        })
    return out


def _commande_to_dict(db: Session, c: CommandeFournisseur) -> Dict[str, Any]:
    f = db.query(Fournisseur).filter(Fournisseur.id == c.fournisseur_id).first()
    return {
        "id": c.id,
        "numero_commande": c.numero_commande,
        "fournisseur_id": c.fournisseur_id,
        "fournisseur_nom": getattr(f, "name", None),
        "date_commande": _d(c.date_commande),
        "date_livraison_prevue": _d(c.date_livraison_prevue),
        "date_livraison_reelle": _d(c.date_livraison_reelle),
        "statut": c.statut,
        "montant_total": _f(c.montant_total),
        "devise": c.devise,
        "mode_paiement": c.mode_paiement,
        "conditions_paiement": c.conditions_paiement,
        "notes": c.notes,
        "lignes": _lignes_to_dict(db, c),
        "createur": c.createur,
        "approbateur": c.approbateur,
        "date_approbation": _d(c.date_approbation),
    }


def lister_commandes(
    db: Session,
    *,
    statut: Optional[str] = None,
    fournisseur_id: Optional[int] = None,
    limite: int = 200,
) -> List[Dict[str, Any]]:
    q = db.query(CommandeFournisseur)
    if statut:
        q = q.filter(CommandeFournisseur.statut == statut)
    if fournisseur_id:
        q = q.filter(CommandeFournisseur.fournisseur_id == fournisseur_id)
    rows = q.order_by(CommandeFournisseur.created_at.desc()).limit(limite).all()
    return [_commande_to_dict(db, c) for c in rows]


def detail_commande(db: Session, commande_id: int) -> Optional[Dict[str, Any]]:
    c = db.query(CommandeFournisseur).filter(
        CommandeFournisseur.id == commande_id).first()
    return _commande_to_dict(db, c) if c else None


def _prochain_numero(db: Session, company_id: Optional[int] = None) -> str:
    """Sequence de commande unique par entreprise et date."""
    today = date.today().strftime("%Y%m%d")
    prefix = (f"CMD-{company_id}-{today}-" if company_id is not None
              else f"CMD-{today}-")
    dernier = (db.query(CommandeFournisseur.numero_commande)
               .filter(CommandeFournisseur.numero_commande.like(f"{prefix}%"))
               .order_by(CommandeFournisseur.numero_commande.desc())
               .first())
    seq = int(dernier[0].rsplit("-", 1)[-1]) + 1 if dernier else 1
    return f"{prefix}{seq:04d}"


def creer_commande(
    db: Session,
    *,
    fournisseur_id: int,
    lignes: List[Dict[str, Any]],
    date_livraison_prevue: Optional[date] = None,
    devise: str = "XAF",
    mode_paiement: Optional[str] = None,
    conditions_paiement: Optional[str] = None,
    notes: Optional[str] = None,
    user: Optional[User] = None,
) -> Dict[str, Any]:
    """Cree une commande fournisseur manuelle avec ses lignes.

    Chaque ligne reference un ``stock_id`` REEL ; le prix unitaire est
    celui fourni, sinon celui de la fiche stock. Si aucun prix n'existe
    nulle part, la ligne est refusee - jamais de 0 invente.
    """
    if not fournisseur_id:
        raise SupplyChainError("fournisseur_id est requis.")
    company_id = getattr(user, "company_id", None)
    if company_id is None:
        company_id = get_current_tenant()

    fournisseur_query = db.query(Fournisseur).filter(
        Fournisseur.id == fournisseur_id)
    if company_id is not None:
        fournisseur_query = fournisseur_query.filter(
            Fournisseur.company_id == company_id)
    fournisseur = fournisseur_query.first()
    if not fournisseur:
        raise SupplyChainError(f"Fournisseur {fournisseur_id} introuvable.")
    if not fournisseur.is_active or not fournisseur.approved:
        raise SupplyChainError(
            "Le fournisseur doit être actif et approuvé avant toute commande.")
    if not lignes:
        raise SupplyChainError("Au moins une ligne de commande est requise.")

    # Pre-validation de TOUTES les lignes avant la premiere ecriture :
    # une ligne invalide refuse la commande entiere, sans orphelin.
    prepares = []
    stocks_vus = set()
    for i, l in enumerate(lignes, start=1):
        stock_id = l.get("stock_id")
        quantite = l.get("quantite_commandee") or l.get("quantite")
        try:
            qte = float(quantite)
        except (TypeError, ValueError):
            qte = float("nan")
        if not stock_id or not math.isfinite(qte) or qte <= 0:
            raise SupplyChainError(
                f"Ligne {i} : stock_id et quantite_commandee > 0 requis.")
        stock_query = db.query(Stock).filter(Stock.id == stock_id)
        if company_id is not None:
            stock_query = stock_query.filter(Stock.company_id == company_id)
        stock = stock_query.first()
        if not stock:
            raise SupplyChainError(f"Ligne {i} : stock {stock_id} introuvable.")
        if not stock.is_active:
            raise SupplyChainError(
                f"Ligne {i} : l’article {stock.code_article} est inactif.")
        if stock.id in stocks_vus:
            raise SupplyChainError(
                f"Ligne {i} : l’article {stock.code_article} figure déjà "
                "dans la commande.")
        stocks_vus.add(stock.id)
        prix = l.get("prix_unitaire")
        if prix is None:
            prix = stock.prix_unitaire
        if prix is None:
            raise SupplyChainError(
                f"Ligne {i} ({stock.code_article}) : aucun prix unitaire "
                "fourni ni present sur la fiche stock - commande refusee "
                "plutot qu'un prix invente.")
        try:
            prix_value = float(prix)
        except (TypeError, ValueError):
            prix_value = float("nan")
        if not math.isfinite(prix_value) or prix_value < 0:
            raise SupplyChainError(
                f"Ligne {i} ({stock.code_article}) : le prix unitaire "
                "doit etre fini et positif ou nul.")
        prepares.append((stock, qte, prix_value, round(qte * prix_value, 2)))

    cmd = CommandeFournisseur(
        company_id=company_id,
        numero_commande=_prochain_numero(db, company_id),
        fournisseur_id=fournisseur_id,
        date_commande=date.today(),
        date_livraison_prevue=date_livraison_prevue,
        statut="en_attente_approbation",
        devise=devise or "XAF",
        mode_paiement=mode_paiement,
        conditions_paiement=conditions_paiement,
        notes=notes,
        createur=getattr(user, "id", None),
    )
    db.add(cmd)
    db.flush()

    montant = 0.0
    for stock, qte, prix, total in prepares:
        montant += total
        db.add(LigneCommandeFournisseur(
            commande_id=cmd.id,
            stock_id=stock.id,
            quantite_commandee=qte,
            prix_unitaire=prix,
            quantite_recue=0,
            prix_total=total,
            statut="en_attente",
            company_id=company_id,
        ))

    cmd.montant_total = round(montant, 2)
    db.commit()
    db.refresh(cmd)
    return _commande_to_dict(db, cmd)


def approuver_commande(
    db: Session, commande_id: int, *, approbateur: User,
) -> Dict[str, Any]:
    """Approuve une commande manuelle par une personne distincte du créateur."""
    company_id = getattr(approbateur, "company_id", None) or get_current_tenant()
    q = db.query(CommandeFournisseur).filter(CommandeFournisseur.id == commande_id)
    if company_id is not None:
        q = q.filter(CommandeFournisseur.company_id == company_id)
    commande = q.first()
    if not commande:
        raise SupplyChainError(f"Commande {commande_id} introuvable.")
    if commande.statut != "en_attente_approbation":
        raise SupplyChainError(
            f"Seule une commande en attente d’approbation peut être approuvée "
            f"(actuel : {commande.statut}).")
    if commande.createur == approbateur.id:
        raise SupplyChainError("Le créateur ne peut pas approuver sa propre commande.")

    commande.statut = "en_cours"
    commande.approbateur = approbateur.id
    commande.date_approbation = date.today()
    db.commit()
    db.refresh(commande)
    return _commande_to_dict(db, commande)


def refuser_commande(
    db: Session, commande_id: int, *, approbateur: User, motif: str,
) -> Dict[str, Any]:
    """Refuse avec motif obligatoire et conserve l’identité du décideur."""
    company_id = getattr(approbateur, "company_id", None) or get_current_tenant()
    q = db.query(CommandeFournisseur).filter(CommandeFournisseur.id == commande_id)
    if company_id is not None:
        q = q.filter(CommandeFournisseur.company_id == company_id)
    commande = q.first()
    if not commande:
        raise SupplyChainError(f"Commande {commande_id} introuvable.")
    if commande.statut != "en_attente_approbation":
        raise SupplyChainError(
            f"Seule une commande en attente d’approbation peut être refusée "
            f"(actuel : {commande.statut}).")
    if commande.createur == approbateur.id:
        raise SupplyChainError("Le créateur ne peut pas décider de sa propre commande.")
    motif = (motif or "").strip()
    if not motif:
        raise SupplyChainError("Un motif de refus non vide est obligatoire.")

    commande.statut = "refuse"
    commande.approbateur = approbateur.id
    commande.date_approbation = date.today()
    trace = f"[REFUSÉE le {date.today().isoformat()} par {approbateur.id}] {motif}"
    commande.notes = f"{commande.notes or ''}\n{trace}"[-2000:]
    db.commit()
    db.refresh(commande)
    return _commande_to_dict(db, commande)


def annuler_commande(
    db: Session, commande_id: int, *, user: Optional[User] = None,
    motif: Optional[str] = None,
) -> Dict[str, Any]:
    """Annule une commande encore 'en_cours'. Une commande livree ou
    partiellement recue ne s'annule pas ici (l'historique est fige)."""
    company_id = getattr(user, "company_id", None) if user is not None else None
    if company_id is None:
        company_id = get_current_tenant()
    q = db.query(CommandeFournisseur).filter(CommandeFournisseur.id == commande_id)
    if company_id is not None:
        q = q.filter(CommandeFournisseur.company_id == company_id)
    c = q.first()
    if not c:
        raise SupplyChainError(f"Commande {commande_id} introuvable.")
    if c.statut not in ("en_attente_approbation", "en_cours"):
        raise SupplyChainError(
            f"Seule une commande en attente ou en cours peut être annulée "
            f"(actuel : {c.statut}).")
    receptions_en_attente = db.query(BonReception).filter(
        BonReception.commande_fournisseur_id == c.id,
        BonReception.statut == "en_attente",
    ).count()
    if receptions_en_attente:
        raise SupplyChainError(
            "La commande a une réception en attente ; traitez-la avant annulation.")
    receptions_validees = db.query(BonReception).filter(
        BonReception.commande_fournisseur_id == c.id,
        BonReception.statut == "valide",
    ).count()
    if receptions_validees:
        raise SupplyChainError(
            "Une réception est déjà validée ; la commande ne peut plus être annulée.")
    c.statut = "annule"
    suffixe = f" - annulee : {motif}" if motif else " - annulee"
    c.notes = ((c.notes or "") + suffixe)[:2000]
    db.commit()
    db.refresh(c)
    return _commande_to_dict(db, c)
