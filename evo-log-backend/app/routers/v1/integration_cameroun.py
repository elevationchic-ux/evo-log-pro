"""Cameroon/CEMAC Integration Router - BSC, CSC, DUM/SYGED, APE

Endpoints réels persistant dans les modèles SQLAlchemy correspondants
(app.models.douane_cameroun). Aucune donnée factice : chaque ligne créée
provient des champs fournis par l'utilisateur et chaque liste est une
vraie requête en base.
"""
from datetime import datetime, date, timedelta
from typing import Optional, Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_perm
from app.models.douane_cameroun import BSC, CSC, DUM, APE, TauxReferenceBEAC
from app.models.magasin import Article, ArticleClient
from app.models.tiers import Client, Tiers, TiersType
from app.models.user import User

router = APIRouter()


def _serialize(obj) -> dict:
    """Sérialise un modèle en dict JSON-compatible (dates incluses)."""
    out = {}
    for col in obj.__table__.columns:
        val = getattr(obj, col.name)
        if isinstance(val, (datetime, date)):
            val = val.isoformat()
        elif val is not None and hasattr(val, "__float__") and not isinstance(val, (int, float, bool, str)):
 # Decimal -> float
            val = float(val)
        out[col.name] = val
    return out


def _company_id(user: User) -> int:
    company_id = getattr(user, "company_id", None)
    if company_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Un rattachement entreprise actif est requis pour les opérations Cameroun.",
        )
    return company_id


def _record_number(prefix: str) -> str:
    return f"{prefix}-{datetime.now().strftime('%Y%m%d%H%M%S')}-{uuid4().hex[:8].upper()}"


def _client_article(db: Session, company_id: int, client_id: int, article_id: int):
    client = db.query(Client).join(Tiers, Client.id == Tiers.id).filter(
        Client.id == client_id,
        Tiers.company_id == company_id,
        Tiers.type == TiersType.CLIENT,
        Tiers.is_active.is_(True),
    ).first()
    article = db.query(Article).filter(
        Article.id == article_id,
        Article.company_id == company_id,
        Article.is_active.is_(True),
    ).first()
    if not client or not article:
        raise HTTPException(
            status_code=400,
            detail="Client ou fiche article absent, inactif ou hors de l'entreprise.",
        )

    links = db.query(ArticleClient).filter(
        ArticleClient.article_id == article_id,
        ArticleClient.company_id == company_id,
        ArticleClient.is_active.is_(True),
    ).all()
    if links and not any(link.client_id == client_id for link in links):
        raise HTTPException(
            status_code=400,
            detail="La fiche article n'est pas associée au client sélectionné.",
        )
    return client, article


@router.get("/referentiels")
def referentiels(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.read")),
):
    """Clients and active articles available to create a BSC/DUM in this company."""
    company_id = _company_id(current_user)
    clients = (
        db.query(Client)
        .join(Tiers, Client.id == Tiers.id)
        .filter(
            Tiers.company_id == company_id,
            Tiers.type == TiersType.CLIENT,
            Tiers.is_active.is_(True),
        )
        .order_by(Tiers.name)
        .all()
    )
    articles = (
        db.query(Article)
        .filter(Article.company_id == company_id, Article.is_active.is_(True))
        .order_by(Article.code)
        .all()
    )
    article_client_links = db.query(ArticleClient).filter(
        ArticleClient.company_id == company_id,
        ArticleClient.is_active.is_(True),
    ).all()
    client_ids_by_article = {}
    for link in article_client_links:
        client_ids_by_article.setdefault(link.article_id, []).append(link.client_id)
    return {
        "success": True,
        "data": {
            "clients": [{"id": item.id, "code": item.code, "name": item.name} for item in clients],
            "articles": [
                {
                    "id": item.id,
                    "code": item.code,
                    "designation": item.designation,
                    "hs_code": item.hs_code,
                    "client_ids": client_ids_by_article.get(item.id, []),
                }
                for item in articles
            ],
        },
    }


# ============ BSC ============
@router.post("/bsc")
def creer_bsc(
    numero_connaisse: str = Query(..., min_length=1, max_length=50),
    navire: str = Query(..., min_length=1, max_length=200),
    port_chargement: str = Query(..., min_length=1, max_length=100),
    port_dechargement: str = Query(..., min_length=1, max_length=100),
    agent: str = Query(..., min_length=1, max_length=100),
    client_id: int = Query(..., gt=0),
    article_id: int = Query(..., gt=0),
    poids_total: Optional[float] = Query(None, gt=0, allow_inf_nan=False),
    valeur_fob: Optional[float] = Query(None, ge=0, allow_inf_nan=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.create")),
):
    """Créer un BSC - Bordereau de Suivi des Cargaisons (CNCC)."""
    company_id = _company_id(current_user)
    if db.query(BSC).filter(
        BSC.company_id == company_id,
        BSC.numero_connaisse == numero_connaisse.strip(),
    ).first():
        raise HTTPException(status_code=409, detail="Un BSC existe déjà pour ce connaissement.")
    client, article = _client_article(db, company_id, client_id, article_id)
    bsc = BSC(
        company_id=company_id,
        numero_bsc=_record_number("BSC"),
        client_id=client.id,
        article_id=article.id,
        numero_connaisse=numero_connaisse,
        navire=navire,
        port_chargement=port_chargement,
        port_dechargement=port_dechargement,
        date_emission=date.today(),
        date_validite=date.today() + timedelta(days=7),
        agent=agent,
        importateur=client.name,
        marchandise=article.designation,
        nomenclature=article.hs_code,
        marchandises_json=[{"article_id": article.id, "code": article.code, "designation": article.designation}],
        poids_brut_tonnes=poids_total,
        valeur_fob=valeur_fob,
        devise="USD" if valeur_fob is not None else None,
        montant_frais_bsc=(valeur_fob * 0.0002) if valeur_fob is not None else None,
        devise_frais="XAF",
        statut="en_attente",)
    db.add(bsc)
    db.commit()
    db.refresh(bsc)
    return {"success": True, "data": _serialize(bsc)}


@router.get("/bsc")
def lister_bsc(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.read")),
):
    """Lister les BSC réellement enregistrés (plus récents d'abord)."""
    rows = (
        db.query(BSC)
        .filter(BSC.company_id == _company_id(current_user))
        .order_by(BSC.created_at.desc(), BSC.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return {"success": True, "data": [_serialize(r) for r in rows]}


@router.get("/bsc/{bsc_id}")
def get_bsc(
    bsc_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.read")),
):
    """Récupérer un BSC par ID."""
    bsc = db.query(BSC).filter(
        BSC.id == bsc_id,
        BSC.company_id == _company_id(current_user),
    ).first()
    if not bsc:
        raise HTTPException(status_code=404, detail="BSC non trouvé")
    return {"success": True, "data": _serialize(bsc)}


# ============ CSC ============
@router.post("/csc")
def demander_csc(
    numero_connaisse: str = Query(..., min_length=1, max_length=50),
    navire: str = Query(..., min_length=1, max_length=200),
    port_origine: str = Query(..., min_length=1, max_length=100),
    port_destination: str = Query(..., min_length=1, max_length=100),
    type_marchandise: Optional[str] = Query(None, max_length=100),
    poids_brut_tonnes: Optional[float] = Query(None, gt=0, allow_inf_nan=False),
    nombre_colis: Optional[int] = Query(None, gt=0),
    valeur_fob: Optional[float] = Query(None, ge=0, allow_inf_nan=False),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.create")),
):
    """Demander un CSC - Certificat de Sécurité Cargaison (INS)."""
    company_id = _company_id(current_user)
    csc = CSC(
        company_id=company_id,
        numero_csc=_record_number("CSC"),
        numero_connaisse=numero_connaisse,
        navire=navire,
        port_origine=port_origine,
        port_destination=port_destination,
        date_demande=date.today(),
        type_marchandise=type_marchandise,
        poids_brut_tonnes=poids_brut_tonnes,
        nombre_colis=nombre_colis,
        valeur_fob=valeur_fob,
        statut="en_attente",)
    db.add(csc)
    db.commit()
    db.refresh(csc)
    return {"success": True, "data": _serialize(csc)}


@router.get("/csc")
def lister_csc(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.read")),
):
    """Lister les CSC réellement enregistrés."""
    rows = (
        db.query(CSC)
        .filter(CSC.company_id == _company_id(current_user))
        .order_by(CSC.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return {"success": True, "data": [_serialize(r) for r in rows]}


# ============ DUM / SYGED ============
@router.post("/dum")
def creer_dum(
    numero_connaisse: str = Query(..., min_length=1, max_length=50),
    type_operation: Literal["import", "export", "transit"] = Query(...),
    regime_douanier: Literal[
        "mise_a_la_consommation", "transit", "admission_temporaire", "entrepot",
    ] = Query(...),
    bureau_douane: str = Query(..., min_length=1, max_length=100),
    declarant: str = Query(..., min_length=1, max_length=200),
    valeur_fob: Optional[float] = Query(None, ge=0, allow_inf_nan=False),
    valeur_caf: Optional[float] = Query(None, ge=0, allow_inf_nan=False),
    taux_change: Optional[float] = Query(None, gt=0, allow_inf_nan=False),
    poids_brut: Optional[float] = Query(None, gt=0, allow_inf_nan=False),
    nombre_colis: Optional[int] = Query(None, gt=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.create")),
):
    """Créer un DUM - Déclaration Unique de Marchandises (SYGED)."""
    company_id = _company_id(current_user)
    bill = db.query(BSC).filter(
        BSC.numero_connaisse == numero_connaisse.strip(),
        BSC.company_id == company_id,
    ).first()
    if not bill or not bill.client_id or not bill.article_id:
        raise HTTPException(
            status_code=400,
            detail="Connaissement introuvable ou sans client/article associés ; complétez d'abord le BSC.",
        )
    client, article = _client_article(db, company_id, bill.client_id, bill.article_id)
    dum = DUM(
        company_id=company_id,
        numero_dum=_record_number("DUM"),
        numero_connaisse=bill.numero_connaisse,
        client_id=client.id,
        article_id=article.id,
        type_operation=type_operation,
        regime_douanier=regime_douanier,
        bureau_douane=bureau_douane,
        date_depot=date.today(),
        declarant=declarant,
        importateur=client.name,
        marchandise=article.designation,
        marchandises_json=[{"article_id": article.id, "code": article.code, "designation": article.designation}],
        nomenclature=article.hs_code,
        poids_brut=poids_brut,
        nombre_colis=nombre_colis,
        valeur_fob=valeur_fob,
        valeur_caf=valeur_caf,
        devise="USD",
        taux_change=taux_change,
        statut="en_attente",)
    db.add(dum)
    db.commit()
    db.refresh(dum)
    return {"success": True, "data": _serialize(dum)}


@router.get("/dum")
def lister_dum(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.read")),
):
    """Lister les DUM réellement enregistrés."""
    rows = (
        db.query(DUM)
        .filter(DUM.company_id == _company_id(current_user))
        .order_by(DUM.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return {"success": True, "data": [_serialize(r) for r in rows]}


# ============ APE ============
@router.post("/ape")
def creer_ape(
    importateur: str = Query(..., min_length=1, max_length=200),
    montant_xaf: float = Query(..., gt=0, allow_inf_nan=False),
    devise: str = Query(..., min_length=3, max_length=3),
    banque: str = Query(..., min_length=1, max_length=100),
    beneficiaire_etranger: Optional[str] = Query(None, max_length=200),
    pays_beneficiaire: Optional[str] = Query(None, max_length=50),
    objet_transfert: Optional[str] = Query(None, max_length=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.create")),
):
    """Créer un APE - Arrêté de Paiement des Étrangers (BEAC)."""
    company_id = _company_id(current_user)
    taux = (
        db.query(TauxReferenceBEAC)
        .filter(
            TauxReferenceBEAC.devise == devise,
            TauxReferenceBEAC.est_taux_officiel == True,  # noqa: E712
            or_(
                TauxReferenceBEAC.company_id == company_id,
                TauxReferenceBEAC.company_id.is_(None),
            ),
        )
        .order_by(TauxReferenceBEAC.date_application.desc())
        .first()
    )
    taux_change = float(taux.taux_moyen) if taux and taux.taux_moyen else None
    ape = APE(
        company_id=company_id,
        numero_ape=_record_number("APE"),
        importateur=importateur,
        montant_xaf=montant_xaf,
        montant_devise=(montant_xaf / taux_change) if taux_change else None,
        devise=devise,
        taux_change=taux_change,
        banque=banque,
        beneficiaire_etranger=beneficiaire_etranger,
        pays_beneficiaire=pays_beneficiaire,
        objet_transfert=objet_transfert,
        date_demande=date.today(),
        statut="en_attente",)
    db.add(ape)
    db.commit()
    db.refresh(ape)
    return {"success": True, "data": _serialize(ape)}


@router.get("/ape")
def lister_ape(
    skip: int = Query(0, ge=0),
    limit: int = Query(100, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.read")),
):
    """Lister les APE réellement enregistrés."""
    rows = (
        db.query(APE)
        .filter(APE.company_id == _company_id(current_user))
        .order_by(APE.id.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return {"success": True, "data": [_serialize(r) for r in rows]}


# ============ Tarifs / Taux BEAC ============
@router.get("/tarifs-douane")
def get_tarifs_douane(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.read")),
):
    """Tarifs de référence BEAC réellement enregistrés (taux de change officiels)."""
    rows = (
        db.query(TauxReferenceBEAC)
        .filter(
            TauxReferenceBEAC.est_taux_officiel == True,  # noqa: E712
            or_(
                TauxReferenceBEAC.company_id == _company_id(current_user),
                TauxReferenceBEAC.company_id.is_(None),
            ),
        )
        .order_by(TauxReferenceBEAC.date_application.desc())
        .all()
    )
    return {"success": True, "data": [_serialize(r) for r in rows]}


# ============ Calcul droits de douane ============
@router.post("/calculer-droits")
def calculer_droits(
    valeur_cif: float = Query(..., gt=0, allow_inf_nan=False),
    taux_douane: float = Query(20.0, ge=0, le=100, allow_inf_nan=False),
    tva: float = Query(19.25, ge=0, le=100, allow_inf_nan=False),
    current_user: User = Depends(require_perm("transit.declaration.read")),
):
    """Calcul des droits de douane CEMAC à partir d'une valeur CIF renseignée.

    Délégué au moteur UNIQUE ``app.services.taxation_douaniere`` (partagé avec
    transit, transit-avance et le calculateur CEMAC) : un même conteneur donne
    désormais le même montant sur tous les écrans. Taux fournis à titre
    d'hypothèse de simulation, aucun montant n'est inventé.
    """
    from app.services.taxation_douaniere import calculer_liquidation

    liq = calculer_liquidation(
        valeur_en_douane=valeur_cif,
        taux_dd_explicite=taux_douane,
        taux_tva_explicite=tva,)
    return {
        "success": True,
        "data": {
            "valeur_cif": liq["valeur_en_douane_xaf"],
            "taux_douane": taux_douane,
            "droits_douane": liq["droit_douane_dd"],
            "redevance_informatique": liq["redevance_informatique"],
            "cci_cemac": liq["cci_cemac"],
            "prelevement_ohada": liq["prelevement_ohada"],
            "base_tva": liq["base_tva"],
            "tva": liq["tva_1925"],
            "precompte_is": liq["precompte_is"],
            "montant_total": liq["total_a_liquider_xaf"],
            "devise": "XAF",
            "source_taux": liq["source_taux"],
            "simulation": liq["simulation"],
            "note": liq["note"],
        },
    }
