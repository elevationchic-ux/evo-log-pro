"""
Removal Slip (Bon d'Enlèvement / Bon de Sortie Magasin) router
Gestion complète des bons d'enlèvement magasin, déstockage et contrôle des sorties
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, or_
from typing import Optional, List
from datetime import datetime, date
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.permissions import require_perm
from app.models.user import User
from app.models.magasin_avance import BonSortie, LigneBonSortie, Peremption
from app.models.magasin import Stock, Entrepot, MouvementStock, MouvementType
from app.models.customer_service import Nantissement, NANTISSEMENT_ACTIF
from app.models.tiers import Client

router = APIRouter()


class LigneRemovalCreate(BaseModel):
    stock_id: int
    quantite_sortie: float = Field(allow_inf_nan=False)
    prix_unitaire: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)
    numero_lot: Optional[str] = None
    date_peremption: Optional[date] = None
    commentaires: Optional[str] = None


class RemovalSlipCreate(BaseModel):
    client_id: int
    entrepot_id: int
    date_sortie: Optional[date] = None
    type_sortie: Optional[str] = "enlevement"  # enlevement, vente, consommation, transfert
    commande_reference: Optional[str] = None
    notes: Optional[str] = None
    lignes: List[LigneRemovalCreate] = Field(default_factory=list)


class RemovalSlipUpdate(BaseModel):
 # `statut` n'est PAS un champ editable les transitions
 # d'etat passent UNIQUEMENT par /validate et /refuse (circuit signature).
 # Le champ est garde ici uniquement pour etre REJETE explicitement (400
 # pedagogique): sans lui, pydantic ignorerait la cle en silence.
    statut: Optional[str] = None
    client_id: Optional[int] = None
    entrepot_id: Optional[int] = None
    notes: Optional[str] = None


@router.get("/")
async def get_removal_slips(
    statut: Optional[str] = Query(None, description="Filtrer par statut (en_attente, valide, refuse)"),
    entrepot_id: Optional[int] = Query(None),
    client_id: Optional[int] = Query(None),
    search: Optional[str] = Query(None, description="Recherche par numéro de bon ou référence"),
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("magasin.stock.read"))
):
    """Liste des bons d'enlèvement magasin avec pagination"""
    query = db.query(BonSortie)

    if statut:
        query = query.filter(BonSortie.statut == statut)
    if entrepot_id:
        query = query.filter(BonSortie.entrepot_id == entrepot_id)
    if client_id:
        query = query.filter(BonSortie.client_id == client_id)
    if search:
        query = query.filter(
            or_(
                BonSortie.numero_bon.ilike(f"%{search}%"),
                BonSortie.commande_reference.ilike(f"%{search}%"),
                BonSortie.notes.ilike(f"%{search}%")
            )
        )

    total = query.count()
    items = query.order_by(desc(BonSortie.date_sortie), desc(BonSortie.id)).offset(skip).limit(limit).all()

    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "items": [
            {
                "id": b.id,
                "numero_bon": b.numero_bon,
                "client_id": b.client_id,
                "entrepot_id": b.entrepot_id,
                "entrepot_nom": b.entrepot.nom if b.entrepot else None,
                "date_sortie": b.date_sortie.isoformat() if b.date_sortie else None,
                "statut": b.statut,
                "type_sortie": b.type_sortie,
                "commande_reference": b.commande_reference,
                "nombre_lignes": len(b.lignes_bon) if b.lignes_bon else 0,
                "created_at": b.created_at.isoformat() if b.created_at else None
            }
            for b in items
        ]
    }


@router.get("/stats")
async def get_removal_slips_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("magasin.stock.read"))
):
    """Statistiques d'enlèvement magasin et sorties de stock"""
    total = db.query(func.count(BonSortie.id)).scalar() or 0
    en_attente = db.query(func.count(BonSortie.id)).filter(BonSortie.statut == "en_attente").scalar() or 0
    valides = db.query(func.count(BonSortie.id)).filter(BonSortie.statut == "valide").scalar() or 0
    refuses = db.query(func.count(BonSortie.id)).filter(BonSortie.statut == "refuse").scalar() or 0

    quantite_totale = (
        db.query(func.sum(LigneBonSortie.quantite_sortie))
        .join(BonSortie, LigneBonSortie.bon_sortie_id == BonSortie.id)
        .filter(BonSortie.statut == "valide")
        .scalar()
        or 0
    )

    return {
        "total_bons_enlevement": total,
        "en_attente": en_attente,
        "valides": valides,
        "refuses": refuses,
        "quantite_totale_enlevee": float(quantite_totale)
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_removal_slip(
    payload: RemovalSlipCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("magasin.mouvement.create"))
):
    """Crée un nouveau bon d'enlèvement avec ses lignes d'articles.

    validations d'existence explicites (client, entrepot, stocks) 
    SQLite n'impose PAS les FK par defaut, sans controle un bon pointerait sur
    des ids inexistants. Numeration provisoire `BE-YYYYMMDD-NNNN` : sequence
    par jour, boucle anti-collision (les suppressions de brouillons laissent
    des trous ; UNIQUE sur numero_bon ne doit jamais exploiter en 500).
    """
    client = db.query(Client).filter(Client.id == payload.client_id).first()
    if not client:
        raise HTTPException(status_code=400,
                            detail=f"Client {payload.client_id} inexistant")
    entrepot = db.query(Entrepot).filter(Entrepot.id == payload.entrepot_id).first()
    if not entrepot:
        raise HTTPException(status_code=400,
                            detail=f"Entrepot {payload.entrepot_id} inexistant")

    stocks = {}
    for item in payload.lignes:
        if item.quantite_sortie is None or float(item.quantite_sortie) <= 0:
            raise HTTPException(status_code=400,
                                detail=f"Quantite invalide pour la ligne stock {item.stock_id}")
        stock = db.query(Stock).filter(Stock.id == item.stock_id).first()
        if not stock:
            raise HTTPException(status_code=400,
                                detail=f"Stock {item.stock_id} inexistant")
        if not stock.is_active:
            raise HTTPException(status_code=400,
                                detail=f"Stock {item.stock_id} inactif")
        if stock.entrepot_id != payload.entrepot_id:
            raise HTTPException(
                status_code=400,
                detail=f"Stock {item.stock_id} non rattache a l'entrepot {payload.entrepot_id}")
        if bool(item.numero_lot) != bool(item.date_peremption):
            raise HTTPException(
                status_code=400,
                detail="Le numero de lot et la date de peremption doivent etre fournis ensemble")
        stocks[stock.id] = stock

    today_str = datetime.now().strftime("%Y%m%d")
    seq = (db.query(func.count(BonSortie.id))
             .filter(BonSortie.numero_bon.like(f"BE-{today_str}-%")).scalar() or 0) + 1
    numero_bon = f"BE-{today_str}-{seq:04d}"
    while db.query(BonSortie.id).filter(BonSortie.numero_bon == numero_bon).first() is not None:
        seq += 1
        numero_bon = f"BE-{today_str}-{seq:04d}"

    bon = BonSortie(
        numero_bon=numero_bon,
        client_id=payload.client_id,
        entrepot_id=payload.entrepot_id,
        date_sortie=payload.date_sortie or date.today(),
        operateur=current_user.id,
        statut="en_attente",
        type_sortie=payload.type_sortie or "enlevement",
        commande_reference=payload.commande_reference,
        notes=payload.notes
    )
    db.add(bon)
    db.flush()

    for item in payload.lignes:
        ligne = LigneBonSortie(
            bon_sortie_id=bon.id,
            stock_id=item.stock_id,
            quantite_sortie=item.quantite_sortie,
            prix_unitaire=(
                item.prix_unitaire if item.prix_unitaire is not None
                else stocks[item.stock_id].prix_unitaire
            ),
            numero_lot=item.numero_lot,
            date_peremption=item.date_peremption,
            commentaires=item.commentaires,
            statut="conforme"
        )
        db.add(ligne)

    db.commit()
    db.refresh(bon)

    return {
        "message": "Bon d'enlèvement créé avec succès",
        "id": bon.id,
        "numero_bon": bon.numero_bon,
        "statut": bon.statut
    }


@router.get("/{id}")
async def get_removal_slip_detail(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("magasin.stock.read"))
):
    """Détail d'un bon d'enlèvement avec ses articles et informations de déstockage"""
    bon = db.query(BonSortie).filter(BonSortie.id == id).first()
    if not bon:
        raise HTTPException(status_code=404, detail=f"Bon d'enlèvement #{id} non trouvé")

    return {
        "id": bon.id,
        "numero_bon": bon.numero_bon,
        "client_id": bon.client_id,
        "entrepot_id": bon.entrepot_id,
        "entrepot_nom": bon.entrepot.nom if bon.entrepot else None,
        "date_sortie": bon.date_sortie.isoformat() if bon.date_sortie else None,
        "date_validation": bon.date_validation.isoformat() if bon.date_validation else None,
        "operateur": bon.operateur,
        "validateur": bon.validateur,
        "statut": bon.statut,
        "type_sortie": bon.type_sortie,
        "commande_reference": bon.commande_reference,
        "notes": bon.notes,
        "created_at": bon.created_at.isoformat() if bon.created_at else None,
        "lignes": [
            {
                "id": ligne.id,
                "stock_id": ligne.stock_id,
                "designation": ligne.stock.designation if ligne.stock else None,
                "code_article": ligne.stock.code_article if ligne.stock else None,
                "quantite_sortie": float(ligne.quantite_sortie),
                "prix_unitaire": float(ligne.prix_unitaire) if ligne.prix_unitaire else None,
                "numero_lot": ligne.numero_lot,
                "statut": ligne.statut,
                "commentaires": ligne.commentaires
            }
            for ligne in (bon.lignes_bon or [])
        ]
    }


@router.put("/{id}")
async def update_removal_slip(
    id: int,
    payload: RemovalSlipUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("magasin.mouvement.modify"))
):
    """Met a jour l'en-tete d'un bon d'enlevement NON signe.

    circuit de signature :
    - `statut` n'est PLUS modifiable ici : passez par /validate (signature =
      decrement reel du stock) ou /refuse. Le PUT allowait jadis de poser
      statut='valide' sans aucun decript  faux document signe.
    - un bon valide ou refuse est IMMUABLE (le magasinier ne peut que valider,
      pas corriger a posteriori un document signe).
    - les LIGNES ne sont jamais modifiables par cette voie (aucun endpoint de
      modification de ligne n'existe, et n'existera pas apres signature).
    """
    bon = db.query(BonSortie).filter(BonSortie.id == id).first()
    if not bon:
        raise HTTPException(status_code=404, detail=f"Bon d'enlèvement #{id} non trouvé")

    data = payload.dict(exclude_unset=True)
    if "statut" in data:
        raise HTTPException(
            status_code=400,
            detail="Le statut ne se modifie pas par PUT : utilisez /validate ou /refuse "
                   "(circuit de signature).",)
    if bon.statut in ("valide", "refuse"):
        raise HTTPException(
            status_code=400,
            detail=f"Bon #{bon.numero_bon} deja signe ({bon.statut}) : document immuable.",)

    for field, value in data.items():
        setattr(bon, field, value)

    db.commit()
    db.refresh(bon)
    return {"message": "Bon d'enlèvement mis à jour", "id": bon.id}


@router.post("/{id}/validate")
async def validate_removal_slip(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("magasin.mouvement.approve"))
):
    """Signe le bon d'enlevement et deduit reellement les stocks.

    sortie de stock reelle et auditable :
    - rupture REFUSEE : l'ancien code faisait `max(0, dispo - qte)`, soit un
    stock qui ne descend jamais sous 0 quel que soit l'ecart demande. Desormais
    un 400 enumerant les lignes en rupture, SANS aucun decript (tout-ou-rien).
    - chaque ligne validee est tracee dans le registre `MouvementStock`
      (SORTIE, quantite_avant/apres, document_reference=numero_bon) : le
      mouvement physique a desormais une ecriture comptable matiere.
    - la signature enregistre le validateur (deja fait) et exige >=1 ligne.
    """
    bon = db.query(BonSortie).filter(BonSortie.id == id).first()
    if not bon:
        raise HTTPException(status_code=404, detail=f"Bon d'enlèvement #{id} non trouvé")

    if bon.statut == "valide":
        raise HTTPException(status_code=400, detail="Ce bon d'enlèvement est déjà validé")
    if bon.statut == "refuse":
        raise HTTPException(status_code=400,
                            detail=f"Bon #{bon.numero_bon} refuse : non revalidable")

    lignes = list(bon.lignes_bon or [])
    if not lignes:
        raise HTTPException(status_code=400,
                            detail=f"Bon #{bon.numero_bon} sans ligne : rien a sortir")

 # Phase 1: verification tout-ou-rien AVANT toute ecriture.
    manquants = []
    lignes_bloquees_nantissement = []
    stock_par_ligne = {}
    stock_restant = {}
    prelevable_restant = {}
    nantissements_par_stock = {}
    peremptions_par_stock = {}
    peremption_restant = {}
    peremption_par_ligne = {}
    for ligne in lignes:
        stock = db.query(Stock).filter(Stock.id == ligne.stock_id).with_for_update().first()
        if not stock:
            raise HTTPException(
                status_code=400,
                detail=f"Ligne {ligne.id} : stock {ligne.stock_id} inexistant")
        if not stock.is_active or stock.entrepot_id != bon.entrepot_id:
            raise HTTPException(
                status_code=400,
                detail=f"Ligne {ligne.id} : stock inactif ou hors de l'entrepot du bon")
        qte = float(ligne.quantite_sortie or 0)
        if not (qte > 0 and qte < float("inf")):
            raise HTTPException(status_code=400,
                                detail=f"Ligne {ligne.id} : quantite invalide ({qte})")
        if stock.id not in stock_restant:
            stock_restant[stock.id] = float(stock.quantite_disponible or 0)
            nantissement_query = db.query(Nantissement).filter(
                Nantissement.code_article == stock.code_article,
                Nantissement.statut == NANTISSEMENT_ACTIF,
                Nantissement.company_id == stock.company_id,
            )
            if stock.entrepot_id is not None:
                nantissement_query = nantissement_query.filter(or_(
                    Nantissement.entrepot_id == stock.entrepot_id,
                    Nantissement.entrepot_id.is_(None)))
            nantissement_query = nantissement_query.with_for_update()
            nantissements_par_stock[stock.id] = sum(
                float(n.quantite_nantie or 0) for n in nantissement_query.all())
            prelevable_restant[stock.id] = max(
                0.0, stock_restant[stock.id] - nantissements_par_stock[stock.id])

            peremptions = (db.query(Peremption)
                           .filter(Peremption.stock_id == stock.id,
                                   Peremption.statut == "actif")
                           .order_by(Peremption.date_peremption.asc(),
                                     Peremption.id.asc())
                           .with_for_update().all())
            peremptions_par_stock[stock.id] = peremptions
            for peremption in peremptions:
                peremption_restant[peremption.id] = float(peremption.quantite or 0)

        dispo = stock_restant[stock.id]
        if qte <= 0:
            raise HTTPException(status_code=400,
                                detail=f"Ligne {ligne.id} : quantite invalide ({qte})")
        if qte > dispo:
            manquants.append({
                "stock_id": stock.id,
                "code_article": stock.code_article,
                "designation": stock.designation,
                "quantite_demandee": qte,
                "quantite_disponible": dispo,
            })
        nantie = nantissements_par_stock[stock.id]
        prelevable = prelevable_restant[stock.id]
        if qte > prelevable:
            lignes_bloquees_nantissement.append({
                "stock_id": stock.id,
                "code_article": stock.code_article,
                "quantite_demandee": qte,
                "quantite_prelevable": prelevable,
                "quantite_nantie": nantie,
            })

        peremptions = peremptions_par_stock[stock.id]
        lots_actifs = [p for p in peremptions if peremption_restant[p.id] > 0]
        lots_fefo = [
            p for p in lots_actifs
            if p.date_peremption and p.date_peremption >= date.today()
        ]
        if lots_actifs and not ligne.numero_lot:
            raise HTTPException(
                status_code=400,
                detail=f"Ligne {ligne.id} : un lot FEFO doit etre selectionne")
        if ligne.numero_lot:
            lot = next((p for p in lots_fefo
                        if p.lot_numero == ligne.numero_lot
                        and p.date_peremption == ligne.date_peremption), None)
            if lot is None:
                raise HTTPException(
                    status_code=400,
                    detail=f"Ligne {ligne.id} : lot absent, expire ou date incorrecte")
            lot_fefo = next((p for p in lots_fefo if peremption_restant[p.id] > 0), None)
            if lot_fefo is not None and lot.id != lot_fefo.id:
                raise HTTPException(
                    status_code=400,
                    detail=f"Ligne {ligne.id} : le lot {lot_fefo.lot_numero} doit sortir en premier (FEFO)")
            lot_disponible = peremption_restant[lot.id]
            if qte > lot_disponible:
                raise HTTPException(
                    status_code=400,
                    detail=f"Ligne {ligne.id} : quantite superieure au lot {lot.lot_numero} ({lot_disponible:g})")
            peremption_restant[lot.id] -= qte
            peremption_par_ligne[ligne.id] = lot

        stock_restant[stock.id] = max(0.0, dispo - qte)
        prelevable_restant[stock.id] = max(0.0, prelevable - qte)
        stock_par_ligne[ligne.id] = (stock, qte, dispo)
    if manquants or lignes_bloquees_nantissement:
        raise HTTPException(
            status_code=400,
            detail={
                "message": (
                    "Rupture de stock : bon non valide, aucun decript effectue"
                    if manquants else
                    "Sortie bloquee par un nantissement : aucun decript effectue"
                ),
                "lignes_en_rupture": manquants,
                "lignes_bloquees_nantissement": lignes_bloquees_nantissement,
            },)

 # Phase 2: decript reel + ecriture du registre des mouvements.
    for ligne in lignes:
        stock, qte, dispo = stock_par_ligne[ligne.id]
        stock.quantite_disponible = dispo - qte
        stock.date_derniere_sortie = datetime.utcnow()
        lot = peremption_par_ligne.get(ligne.id)
        if lot is not None:
            lot.quantite = peremption_restant[lot.id]
            if peremption_restant[lot.id] <= 0:
                lot.statut = "consomme"
        db.add(MouvementStock(
            company_id=stock.company_id,
            reference=f"{bon.numero_bon}/L{ligne.id}",
            stock_id=stock.id,
            type_mouvement=MouvementType.SORTIE,
            quantite=qte,
            quantite_avant=dispo,
            quantite_apres=dispo - qte,
            prix_unitaire=ligne.prix_unitaire,
            valeur_totale=(
                qte * float(ligne.prix_unitaire)
                if ligne.prix_unitaire is not None else None
            ),
            raison=(
                f"Bon de sortie valide - lot {ligne.numero_lot}"
                if ligne.numero_lot else "Bon de sortie valide"
            ),
            document_reference=bon.numero_bon,
            operateur_id=current_user.id,))

    bon.statut = "valide"
    bon.validateur = current_user.id
    bon.date_validation = date.today()

    db.commit()
    return {
        "message": "Bon d'enlèvement validé et stock décrémenté avec succès",
        "id": bon.id,
        "numero_bon": bon.numero_bon,
        "statut": bon.statut,
        "mouvements_enregistres": len(lignes),
    }


class RemovalSlipRefus(BaseModel):
    motif: str


@router.post("/{id}/refuse")
async def refuse_removal_slip(
    id: int,
    payload: RemovalSlipRefus,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("magasin.mouvement.approve"))
):
    """Refuse (signe negatives) le bon : statut `refuse`, AUCUN decript.

    Le motif est obligatoire et trace dans `notes`  un refus sans raison
    n'est pas opposable. La liste/stats filtraient deja sur `refuse` ; seuls
    les endpoints de signature font desormais passer a cet etat.
    """
    bon = db.query(BonSortie).filter(BonSortie.id == id).first()
    if not bon:
        raise HTTPException(status_code=404, detail=f"Bon d'enlèvement #{id} non trouvé")
    if bon.statut != "en_attente":
        raise HTTPException(status_code=400,
                            detail=f"Bon #{bon.numero_bon} deja signe ({bon.statut})")
    motif = (payload.motif or "").strip()
    if not motif:
        raise HTTPException(status_code=400, detail="Un refus exige un motif non vide")

    bon.statut = "refuse"
    bon.validateur = current_user.id
    bon.date_validation = date.today()
    bon.notes = f"{bon.notes + chr(10) if bon.notes else ''}[REFUS {date.today().isoformat()}] {motif}"

    db.commit()
    return {"message": "Bon d'enlèvement refusé", "id": bon.id,
            "numero_bon": bon.numero_bon, "statut": bon.statut}


@router.get("/{id}/pdf")
async def telecharger_bon_sortie_pdf(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("magasin.stock.read"))
):
    """Editer le bon de sortie en PDF (P2 #10 : impression + circuit signature).

    Les blocs signataires sont IMPRIMES (nom/date reels quand le bon est
    signe, zone vierge sinon) : le systeme ne simule jamais une signature
    manuscrite numerique. 503 honnete si la chaine WeasyPrint est absente
    (rendu reellement indisponible, jamais un faux PDF ; cf. pdf_generator).
    """
    from fastapi import Response
    from app.models.tenant import Company
    from app.utils.pdf_generator import generer_pdf

    bon = db.query(BonSortie).filter(BonSortie.id == id).first()
    if not bon:
        raise HTTPException(status_code=404, detail=f"Bon d'enlèvement #{id} non trouvé")

    client = db.query(Client).filter(Client.id == bon.client_id).first() if bon.client_id else None
    company = db.query(Company).filter(Company.id == current_user.company_id).first() \
        if getattr(current_user, "company_id", None) else None

    def _user_nom(user_id):
        if not user_id:
            return None
        u = db.query(User).filter(User.id == user_id).first()
        if not u:
            return f"#{user_id}"
        return u.full_name or u.username

    lignes = []
    for ligne in (bon.lignes_bon or []):
        stock = ligne.stock
        lignes.append({
            "designation": stock.designation if stock else "(stock supprime)",
            "code_article": stock.code_article if stock else None,
            "quantite": float(ligne.quantite_sortie or 0),
            "unite": (stock.unite_mesure if stock and stock.unite_mesure else ""),
            "numero_lot": ligne.numero_lot,
            "prix_unitaire": float(ligne.prix_unitaire or 0),
        })

    pdf = generer_pdf("bon_sortie.html.j2", {
        "bon": bon,
        "client": client,
        "company": company,
        "lignes": lignes,
        "nom_operateur": _user_nom(bon.operateur),
        "nom_validateur": _user_nom(bon.validateur) if bon.statut == "valide" else None,
    })
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'inline; filename="bon-sortie-{bon.numero_bon}.pdf"'},)


@router.delete("/{id}")
async def delete_removal_slip(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("magasin.mouvement.modify"))
):
    """Supprime un bon d'enlèvement non validé"""
    bon = db.query(BonSortie).filter(BonSortie.id == id).first()
    if not bon:
        raise HTTPException(status_code=404, detail=f"Bon d'enlèvement #{id} non trouvé")

    if bon.statut in ("valide", "refuse"):
        raise HTTPException(
            status_code=400,
            detail=f"Impossible de supprimer un bon signé ({bon.statut})")

 # Supprimer les lignes
    db.query(LigneBonSortie).filter(LigneBonSortie.bon_sortie_id == bon.id).delete()
    db.delete(bon)
    db.commit()

    return {"message": f"Bon d'enlèvement #{id} supprimé"}