"""
Bill of Loading (Connaissement Maritime / BSC) router
Gestion complète des connaissements maritimes et bulletins de soumission (BSC/CNCC, CSC)
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from sqlalchemy import func, desc, or_
from typing import Optional, List
from datetime import datetime, date
from uuid import uuid4
from pydantic import BaseModel, Field

from app.core.database import get_db
from app.core.security import get_current_user
from app.core.permissions import require_perm
from app.models.user import User
from app.models.douane_cameroun import BSC, CSC
from app.models.transit import DossierTransit
from app.models.magasin import Article, ArticleClient
from app.models.tiers import Client

router = APIRouter()


def _scope_bl(query, model, current_user):
    if getattr(current_user, "company_id", None):
        return query.filter(model.company_id == current_user.company_id)
    return query


def _validate_article_client_associations(
    db: Session,
    client_id: int,
    article_ids: set,
) -> None:
    """Bloque les associations explicites incompatibles.

    Les fiches legacy sans aucune association restent compatibles avec les
    anciens dossiers; dès qu'une liste explicite existe pour un article,
    elle devient contraignante.
    """
    for article_id in article_ids:
        configured = db.query(ArticleClient).filter(
            ArticleClient.article_id == article_id,
            ArticleClient.is_active.is_(True),
        ).all()
        if configured and not any(link.client_id == client_id for link in configured):
            raise HTTPException(
                status_code=400,
                detail="Cette fiche article n'est pas associee au client selectionne",
            )


class BLCommodity(BaseModel):
    article_id: int
    nombre_colis: Optional[int] = Field(default=None, ge=0)
    poids_brut_tonnes: Optional[float] = Field(default=None, ge=0)
    poids_net_tonnes: Optional[float] = Field(default=None, ge=0)
    valeur_fob: Optional[float] = Field(default=None, ge=0)
    valeur_caf: Optional[float] = Field(default=None, ge=0)


class BLCreate(BaseModel):
    numero_connaisse: str
    navire: str
    voyage: Optional[str] = None
    port_chargement: str
    port_dechargement: str
    date_emission: Optional[date] = None
    agent: str
    importateur: str
    poids_brut_tonnes: Optional[float] = None
    valeur_fob: Optional[float] = None
    valeur_caf: Optional[float] = None
    devise: Optional[str] = "USD"
    montant_frais_bsc: Optional[float] = None
    client_id: Optional[int] = None
    article_id: Optional[int] = None
    marchandise: Optional[str] = None
    nomenclature: Optional[str] = None
    nombre_colis: Optional[int] = None
    poids_net_tonnes: Optional[float] = None
    marchandises: Optional[List[BLCommodity]] = None
    notes: Optional[str] = None


class BLUpdate(BaseModel):
    navire: Optional[str] = None
    voyage: Optional[str] = None
    port_chargement: Optional[str] = None
    port_dechargement: Optional[str] = None
    agent: Optional[str] = None
    importateur: Optional[str] = None
    poids_brut_tonnes: Optional[float] = None
    valeur_fob: Optional[float] = None
    valeur_caf: Optional[float] = None
    statut: Optional[str] = None
    reference_cncc: Optional[str] = None
    client_id: Optional[int] = None
    article_id: Optional[int] = None
    marchandise: Optional[str] = None
    nomenclature: Optional[str] = None
    nombre_colis: Optional[int] = None
    poids_net_tonnes: Optional[float] = None
    marchandises: Optional[List[BLCommodity]] = None
    notes: Optional[str] = None


@router.get("/")
async def get_bills_of_loading(
    statut: Optional[str] = Query(None, description="Filtrer par statut (en_attente, valide, expire, annule)"),
    search: Optional[str] = Query(None, description="Recherche par numéro de connaissement, navire ou importateur"),
    port_dechargement: Optional[str] = Query(None),
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.read"))
):
    """Liste tous les connaissements et leurs Bulletins de Soumission Connaissement (BSC)"""
    query = _scope_bl(db.query(BSC), BSC, current_user)

    if statut:
        query = query.filter(BSC.statut == statut)
    if port_dechargement:
        query = query.filter(BSC.port_dechargement.ilike(f"%{port_dechargement}%"))
    if search:
        query = query.filter(
            or_(
                BSC.numero_connaisse.ilike(f"%{search}%"),
                BSC.numero_bsc.ilike(f"%{search}%"),
                BSC.navire.ilike(f"%{search}%"),
                BSC.importateur.ilike(f"%{search}%"),
                BSC.agent.ilike(f"%{search}%"),)
        )

    total = query.count()
    items = query.order_by(desc(BSC.created_at)).offset(skip).limit(limit).all()

    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "items": [
            {
                "id": bsc.id,
                "numero_bsc": bsc.numero_bsc,
                "numero_connaisse": bsc.numero_connaisse,
                "client_id": bsc.client_id,
                "article_id": bsc.article_id,
                "marchandise": bsc.marchandise,
                "nomenclature": bsc.nomenclature,
                "nombre_colis": bsc.nombre_colis,
                "poids_net_tonnes": float(bsc.poids_net_tonnes) if bsc.poids_net_tonnes is not None else None,
                "marchandises": bsc.marchandises_json,
                "navire": bsc.navire,
                "voyage": bsc.voyage,
                "port_chargement": bsc.port_chargement,
                "port_dechargement": bsc.port_dechargement,
                "date_emission": bsc.date_emission.isoformat() if bsc.date_emission else None,
                "date_validite": bsc.date_validite.isoformat() if bsc.date_validite else None,
                "agent": bsc.agent,
                "importateur": bsc.importateur,
                "poids_brut_tonnes": float(bsc.poids_brut_tonnes) if bsc.poids_brut_tonnes is not None else None,
                "valeur_fob": float(bsc.valeur_fob) if bsc.valeur_fob is not None else None,
                "valeur_caf": float(bsc.valeur_caf) if bsc.valeur_caf is not None else None,
                "devise": bsc.devise,
                "montant_frais_bsc": float(bsc.montant_frais_bsc) if bsc.montant_frais_bsc is not None else None,
                "statut": bsc.statut,
                "reference_cncc": bsc.reference_cncc,
                "date_validation": bsc.date_validation.isoformat() if bsc.date_validation else None,
                "created_at": bsc.created_at.isoformat() if bsc.created_at else None
            }
            for bsc in items
        ]
    }


@router.get("/stats")
async def get_bl_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.read"))
):
    """Métriques consolidées des connaissements et soumissions douanières"""
    base = _scope_bl(db.query(BSC), BSC, current_user)
    total_bl = base.with_entities(func.count(BSC.id)).scalar() or 0
    en_attente = base.with_entities(func.count(BSC.id)).filter(BSC.statut == "en_attente").scalar() or 0
    valides = base.with_entities(func.count(BSC.id)).filter(BSC.statut == "valide").scalar() or 0
    tonnage_total = base.with_entities(func.sum(BSC.poids_brut_tonnes)).scalar() or 0
    valeur_caf_totale = base.with_entities(func.sum(BSC.valeur_caf)).scalar() or 0
    frais_bsc_total = base.with_entities(func.sum(BSC.montant_frais_bsc)).scalar() or 0

    return {
        "total_connaissements": total_bl,
        "en_attente_validation": en_attente,
        "valides": valides,
        "tonnage_total_tonnes": float(tonnage_total),
        "valeur_caf_totale": float(valeur_caf_totale),
        "frais_bsc_collectes": float(frais_bsc_total)
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_bill_of_loading(
    payload: BLCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.create"))
):
    """Enregistre un nouveau connaissement maritime avec son BSC"""
    if payload.client_id is None and payload.article_id is None and not payload.marchandises:
        raise HTTPException(status_code=400, detail="Selectionnez le client et le code article du connaissement")
    if payload.client_id is None:
        raise HTTPException(status_code=400, detail="Selectionnez le client proprietaire du connaissement")
    if payload.article_id is None and not payload.marchandises:
        raise HTTPException(status_code=400, detail="Selectionnez un code article pour ce client")

    client_query = db.query(Client).filter(
        Client.id == payload.client_id,
        Client.is_active.is_(True),
    )
    if getattr(current_user, "company_id", None):
        client_query = client_query.filter(Client.company_id == current_user.company_id)
    client_obj = client_query.first()
    if not client_obj:
        raise HTTPException(status_code=400, detail="Client introuvable ou inactif dans cette organisation")

    company_id = getattr(current_user, "company_id", None) or getattr(client_obj, "company_id", None)
    if company_id is None:
        raise HTTPException(
            status_code=403,
            detail="Un rattachement entreprise actif est requis pour les connaissements.",
        )
    if db.query(BSC).filter(
        BSC.company_id == company_id,
        BSC.numero_connaisse == payload.numero_connaisse.strip(),
    ).first():
        raise HTTPException(
            status_code=409,
            detail="Un connaissement portant ce numéro existe déjà dans l'entreprise.",
        )

    submitted_lines = payload.marchandises or [
        BLCommodity(
            article_id=payload.article_id,
            nombre_colis=payload.nombre_colis,
            poids_brut_tonnes=payload.poids_brut_tonnes,
            poids_net_tonnes=payload.poids_net_tonnes,
            valeur_fob=payload.valeur_fob,
            valeur_caf=payload.valeur_caf,
        )
    ]
    if not submitted_lines:
        raise HTTPException(status_code=400, detail="Ajoutez au moins une marchandise au connaissement")
    article_ids = {line.article_id for line in submitted_lines}
    article_query = db.query(Article).filter(
        Article.id.in_(article_ids),
        Article.is_active.is_(True),
    )
    if getattr(current_user, "company_id", None):
        article_query = article_query.filter(Article.company_id == current_user.company_id)
    articles_by_id = {article.id: article for article in article_query.all()}
    if article_ids != set(articles_by_id):
        raise HTTPException(status_code=400, detail="Une ou plusieurs fiches article sont introuvables ou inactives dans cette organisation")
    _validate_article_client_associations(
        db, payload.client_id, article_ids)

    first_line = submitted_lines[0]
    first_article = articles_by_id[first_line.article_id]
    def total_for(field):
        values = [getattr(line, field) for line in submitted_lines]
        return sum(value for value in values if value is not None) if any(value is not None for value in values) else None

    total_packages = total_for("nombre_colis")
    total_gross = total_for("poids_brut_tonnes")
    total_net = total_for("poids_net_tonnes")
    total_fob = total_for("valeur_fob")
    total_caf = total_for("valeur_caf")
    lines_json = []
    for line in submitted_lines:
        article = articles_by_id[line.article_id]
        if line.valeur_caf is not None and line.valeur_fob is not None and line.valeur_caf < line.valeur_fob:
            raise HTTPException(status_code=400, detail="La valeur CAF d'une marchandise ne peut etre inferieure a sa valeur FOB")
        lines_json.append({
            **line.model_dump(),
            "code": article.code,
            "designation": article.designation,
            "hs_code": article.hs_code,
        })

    emission_date = payload.date_emission or date.today()

    bsc = BSC(
        company_id=company_id,
        numero_bsc=f"BSC-CM-{datetime.now():%Y%m%d}-{uuid4().hex.upper()}",
        numero_connaisse=payload.numero_connaisse,
        client_id=payload.client_id,
        article_id=first_article.id,
        marchandise=payload.marchandise or first_article.designation,
        nomenclature=payload.nomenclature or first_article.hs_code,
        nombre_colis=total_packages,
        poids_net_tonnes=total_net,
        marchandises_json=lines_json,
        navire=payload.navire,
        voyage=payload.voyage,
        port_chargement=payload.port_chargement,
        port_dechargement=payload.port_dechargement,
        date_emission=emission_date,
        agent=payload.agent,
        importateur=payload.importateur,
        poids_brut_tonnes=total_gross,
        valeur_fob=total_fob,
        valeur_caf=total_caf,
        devise=payload.devise or "USD",
        montant_frais_bsc=payload.montant_frais_bsc,
        statut="en_attente",
        notes=payload.notes
    )

    db.add(bsc)
    db.commit()
    db.refresh(bsc)

    return {
        "message": "Connaissement et BSC créés avec succès",
        "bsc_id": bsc.id,
        "numero_bsc": bsc.numero_bsc,
        "numero_connaisse": bsc.numero_connaisse
    }


@router.get("/{id}")
async def get_bill_of_loading_detail(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.read"))
):
    """Détail d'un connaissement, avec inspection CSC et dossier de transit associé"""
    bsc = _scope_bl(db.query(BSC).filter(BSC.id == id), BSC, current_user).first()
    if not bsc:
        raise HTTPException(status_code=404, detail=f"Connaissement BSC #{id} non trouvé")

 # Recherche éventuelle d'un certificat de sécurité CSC correspondant
    csc_query = db.query(CSC).filter(CSC.numero_connaisse == bsc.numero_connaisse)
    csc = _scope_bl(csc_query, CSC, current_user).first()

 # Dossier transit lié
    dossier_query = db.query(DossierTransit).filter(DossierTransit.numero_connaisse == bsc.numero_connaisse)
    dossier = _scope_bl(dossier_query, DossierTransit, current_user).first()

    return {
        "id": bsc.id,
        "numero_bsc": bsc.numero_bsc,
        "numero_connaisse": bsc.numero_connaisse,
        "client_id": bsc.client_id,
        "article_id": bsc.article_id,
        "marchandise": bsc.marchandise,
        "nomenclature": bsc.nomenclature,
        "nombre_colis": bsc.nombre_colis,
        "poids_net_tonnes": float(bsc.poids_net_tonnes) if bsc.poids_net_tonnes is not None else None,
        "marchandises": bsc.marchandises_json,
        "navire": bsc.navire,
        "voyage": bsc.voyage,
        "port_chargement": bsc.port_chargement,
        "port_dechargement": bsc.port_dechargement,
        "date_emission": bsc.date_emission.isoformat() if bsc.date_emission else None,
        "date_validite": bsc.date_validite.isoformat() if bsc.date_validite else None,
        "agent": bsc.agent,
        "importateur": bsc.importateur,
        "poids_brut_tonnes": float(bsc.poids_brut_tonnes) if bsc.poids_brut_tonnes else None,
        "valeur_fob": float(bsc.valeur_fob) if bsc.valeur_fob else None,
        "valeur_caf": float(bsc.valeur_caf) if bsc.valeur_caf else None,
        "devise": bsc.devise,
        "montant_frais_bsc": float(bsc.montant_frais_bsc) if bsc.montant_frais_bsc else None,
        "statut": bsc.statut,
        "reference_cncc": bsc.reference_cncc,
        "date_validation": bsc.date_validation.isoformat() if bsc.date_validation else None,
        "date_paiement": bsc.date_paiement.isoformat() if bsc.date_paiement else None,
        "notes": bsc.notes,
        "csc": {
            "numero_csc": csc.numero_csc,
            "resultat_inspection": csc.resultat_inspection,
            "statut": csc.statut,
            "inspecteur": csc.inspecteur
        } if csc else None,
        "dossier_transit": {
            "id": dossier.id,
            "numero_dossier": dossier.numero_dossier,
            "statut": dossier.statut.value if hasattr(dossier.statut, 'value') else str(dossier.statut)
        } if dossier else None
    }


@router.put("/{id}")
async def update_bill_of_loading(
    id: int,
    payload: BLUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.modify"))
):
    """Met à jour les informations d'un connaissement"""
    bsc = _scope_bl(db.query(BSC).filter(BSC.id == id), BSC, current_user).first()
    if not bsc:
        raise HTTPException(status_code=404, detail=f"Connaissement BSC #{id} non trouvé")

    update_data = payload.dict(exclude_unset=True)
    if "reference_cncc" in update_data:
        raise HTTPException(
            status_code=400,
            detail="La reference CNCC doit etre enregistree via l'action de visa avec la reference reelle.",
        )
    if update_data.get("statut") == "valide":
        raise HTTPException(
            status_code=400,
            detail="Utilisez l'action de visa CNCC avec une reference reelle pour valider le BSC.",
        )
    if "statut" in update_data and update_data["statut"] not in {"en_attente", "expire", "annule"}:
        raise HTTPException(status_code=400, detail="Statut BSC invalide")
    line_fields = {
        "article_id", "marchandise", "nomenclature", "nombre_colis",
        "poids_brut_tonnes", "poids_net_tonnes", "valeur_fob", "valeur_caf",
    }
    if line_fields.intersection(update_data) and "marchandises" not in update_data:
        raise HTTPException(
            status_code=400,
            detail="Mettez a jour les champs article et marchandises ensemble.",
        )
    if "marchandises" in update_data:
        submitted_lines = update_data.pop("marchandises")
        if not submitted_lines:
            raise HTTPException(status_code=400, detail="Ajoutez au moins une marchandise au connaissement")
        article_ids = {line["article_id"] for line in submitted_lines}
        article_query = db.query(Article).filter(
            Article.id.in_(article_ids),
            Article.is_active.is_(True),
        )
        if getattr(current_user, "company_id", None):
            article_query = article_query.filter(Article.company_id == current_user.company_id)
        articles_by_id = {article.id: article for article in article_query.all()}
        if article_ids != set(articles_by_id):
            raise HTTPException(status_code=400, detail="Une ou plusieurs fiches article sont introuvables ou inactives")
        normalized_lines = []
        for line in submitted_lines:
            article = articles_by_id[line["article_id"]]
            if line.get("valeur_fob") is not None and line.get("valeur_caf") is not None and line["valeur_caf"] < line["valeur_fob"]:
                raise HTTPException(status_code=400, detail="La valeur CAF d'une marchandise ne peut etre inferieure a sa valeur FOB")
            normalized_lines.append({
                **line,
                "code": article.code,
                "designation": article.designation,
                "hs_code": article.hs_code,
            })
        first_article = articles_by_id[normalized_lines[0]["article_id"]]
        update_data["marchandises_json"] = normalized_lines
        update_data.setdefault("article_id", first_article.id)
        update_data.setdefault("marchandise", first_article.designation)
        update_data.setdefault("nomenclature", first_article.hs_code)
        for target, source in (
            ("nombre_colis", "nombre_colis"),
            ("poids_brut_tonnes", "poids_brut_tonnes"),
            ("poids_net_tonnes", "poids_net_tonnes"),
            ("valeur_fob", "valeur_fob"),
            ("valeur_caf", "valeur_caf"),
        ):
            values = [line.get(source) for line in normalized_lines]
            update_data[target] = sum(value for value in values if value is not None) if any(value is not None for value in values) else None
    if "client_id" in update_data:
        client_id = update_data["client_id"]
        client_query = db.query(Client).filter(Client.id == client_id, Client.is_active.is_(True))
        if getattr(current_user, "company_id", None):
            client_query = client_query.filter(Client.company_id == current_user.company_id)
        if client_id is not None and not client_query.first():
            raise HTTPException(status_code=400, detail="Client introuvable ou inactif")
    if "article_id" in update_data:
        article_id = update_data["article_id"]
        article_query = db.query(Article).filter(Article.id == article_id, Article.is_active.is_(True))
        if getattr(current_user, "company_id", None):
            article_query = article_query.filter(Article.company_id == current_user.company_id)
        if article_id is not None and not article_query.first():
            raise HTTPException(status_code=400, detail="Article introuvable ou inactif")
    final_client_id = update_data.get("client_id", bsc.client_id)
    final_article_id = update_data.get("article_id", bsc.article_id)
    if (
        {"client_id", "article_id"}.intersection(update_data)
        and (final_client_id is None or final_article_id is None)
    ):
        raise HTTPException(
            status_code=400,
            detail="Un BSC cree avec les nouveaux controles doit conserver son client et son code article.",
        )
    if (final_client_id is None) != (final_article_id is None):
        raise HTTPException(
            status_code=400,
            detail="Le connaissement exige un client et un code article ensemble")
    submitted_article_ids = {
        line.get("article_id")
        for line in (update_data.get("marchandises_json", bsc.marchandises_json) or [])
        if isinstance(line, dict) and line.get("article_id") is not None
    }
    if not submitted_article_ids and final_article_id is not None:
        submitted_article_ids = {final_article_id}
    if final_client_id is not None:
        _validate_article_client_associations(
            db, final_client_id, submitted_article_ids)
    for field, value in update_data.items():
        setattr(bsc, field, value)

    bsc.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(bsc)

    return {"message": "Connaissement mis à jour avec succès", "id": bsc.id}


@router.post("/{id}/validate")
async def validate_bill_of_loading(
    id: int,
    reference_cncc: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.modify"))
):
    """
    Marque le BSC comme validé en enregistrant la référence CNCC ÉMISE HORS LIGNE.

    EVO-LOG ne communique pas avec le CNCC : aucune validation n'est effectuée
    ici et aucune référence n'est inventée. Le déclarant saisit le numéro de
    visa que le CNCC a réellement délivré (anti-fraude : sans l'ancien code,
    un BSC non visé ne peut plus afficher « validé par le CNCC »).
    """
    bsc = _scope_bl(db.query(BSC).filter(BSC.id == id), BSC, current_user).first()
    if not bsc:
        raise HTTPException(status_code=404, detail=f"Connaissement BSC #{id} non trouvé")

    if not reference_cncc or not reference_cncc.strip():
        raise HTTPException(
            status_code=400,
            detail=(
                "reference_cncc obligatoire : EVO-LOG ne valide pas les BSC à la place "
                "du CNCC et n'invente aucune référence. Saisissez le numéro de visa CNCC "
                "réellement émis pour ce connaissement."
            ),)

    bsc.statut = "valide"
    bsc.reference_cncc = reference_cncc.strip()
    bsc.date_validation = date.today()
    bsc.updated_at = datetime.utcnow()

    db.commit()
    return {
        "message": "BSC marqué comme validé : référence CNCC saisie manuellement (aucun échange avec le CNCC)",
        "id": bsc.id,
        "reference_cncc": bsc.reference_cncc,
        "statut": bsc.statut,
        "validation_automatique_cncc": False
    }


@router.delete("/{id}")
async def delete_bill_of_loading(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("transit.declaration.modify"))
):
    """Supprime un enregistrement de connaissement"""
    bsc = _scope_bl(db.query(BSC).filter(BSC.id == id), BSC, current_user).first()
    if not bsc:
        raise HTTPException(status_code=404, detail=f"Connaissement BSC #{id} non trouvé")

    db.delete(bsc)
    db.commit()
    return {"message": f"Connaissement #{id} supprimé avec succès"}