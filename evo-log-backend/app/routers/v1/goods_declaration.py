"""
Goods Declaration (Déclaration Unique de Marchandises - DUM / CAMCIS) router
Gestion complète des déclarations en douane de marchandises selon le code douanier CEMAC/Cameroun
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
from app.models.user import User
from app.models.douane_cameroun import DUM, BV, TauxReferenceBEAC
from app.models.magasin import Article, ArticleClient
from app.models.tiers import Client
from app.models.douane_cameroun import BSC
from app.services.taxation_douaniere import calculer_liquidation

router = APIRouter()

_REGIME_CODES = {
    "mise à la consommation": "IM4",
    "im4": "IM4",
    "transit": "IM8",
    "im8": "IM8",
}


def _scope_dum(query, model, current_user):
    if getattr(current_user, "company_id", None):
        return query.filter(model.company_id == current_user.company_id)
    return query


def _validate_article_client_associations(
    db: Session,
    client_id: int,
    article_ids: set,
) -> None:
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


def _calculate_dum_liquidation(
    db: Session,
    valeur_caf: float,
    taux_change: float,
    code_sh: Optional[str],
    taux_dd: Optional[float],
    origine: Optional[str],
    regime_douanier: str,
):
    if valeur_caf <= 0 or taux_change <= 0:
        raise HTTPException(status_code=400, detail="Les valeurs CAF et le taux de change doivent etre positifs")
    if not 0 <= (taux_dd if taux_dd is not None else 0) <= 100:
        raise HTTPException(status_code=400, detail="Le taux DD doit etre compris entre 0 et 100 %")
    if not origine or not origine.strip():
        raise HTTPException(
            status_code=400,
            detail="origine obligatoire : selectionnez la zone douaniere reelle du produit.",
        )
    if origine.strip().upper() not in {"HORS_ZONE", "CEMAC", "UEAC", "ZLECAF"}:
        raise HTTPException(
            status_code=400,
            detail="Origine non reconnue : utilisez HORS_ZONE, CEMAC, UEAC ou ZLECAF.",
        )
    regime_code = _REGIME_CODES.get(regime_douanier.strip().lower())
    if regime_code is None:
        raise HTTPException(
            status_code=400,
            detail="Regime non pris en charge par le calculateur; utilisez IM4 ou Transit/IM8.",
        )
    try:
        return calculer_liquidation(
            valeur_en_douane=valeur_caf * taux_change,
            db=db,
            code_sh=code_sh,
            taux_dd_explicite=taux_dd / 100 if taux_dd is not None else None,
            origine=origine.strip(),
            regime=regime_code,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


class DUMCommodity(BaseModel):
    article_id: int
    nombre_colis: Optional[int] = Field(default=None, ge=0)
    poids_brut: Optional[float] = Field(default=None, ge=0)
    poids_net: Optional[float] = Field(default=None, ge=0)
    valeur_fob: Optional[float] = Field(default=None, ge=0)
    valeur_caf: float = Field(gt=0)
    taux_dd: Optional[float] = Field(default=None, ge=0, le=100)


def _aggregate_dum_liquidations(lines):
    if len(lines) == 1:
        result = dict(lines[0]["liquidation"])
        result["marchandises"] = lines
        return result
    monetary_fields = (
        "valeur_en_douane_xaf", "valeur_cif_xaf", "valeur_caf_xaf",
        "droit_douane_dd", "redevance_informatique", "cci_cemac",
        "prelevement_ohada", "base_tva", "tva_1925", "precompte_is",
        "total_a_liquider_xaf",
    )
    result = {
        key: round(sum(float(line["liquidation"][key]) for line in lines), 2)
        for key in monetary_fields
    }
    result.update({
        "devise": "XAF",
        "regime": lines[0]["liquidation"]["regime"],
        "origine": lines[0]["liquidation"]["origine"],
        "source_taux": "multi_lignes",
        "simulation": any(line["liquidation"]["simulation"] for line in lines),
        "note": "Total consolide des lignes ci-dessous; chaque taux SH et chaque montant restent detailles par article.",
        "marchandises": lines,
    })
    return result


class DUMCreate(BaseModel):
    numero_connaisse: Optional[str] = None
    client_id: Optional[int] = None
    article_id: Optional[int] = None
    dossier_transit_id: Optional[int] = None
    type_operation: str = "import"  # import, export, transit
    regime_douanier: str = "Mise à la consommation"
    bureau_douane: str
    date_depot: Optional[date] = None
    declarant: str
    numero_agrement: Optional[str] = None
    importateur: str
    numero_contribuable: Optional[str] = None
    marchandise: Optional[str] = None
    nomenclature: Optional[str] = None  # Code SH
    poids_brut: Optional[float] = None
    poids_net: Optional[float] = None
    nombre_colis: Optional[int] = None
    valeur_fob: Optional[float] = None
    valeur_caf: Optional[float] = None
    devise: Optional[str] = "USD"
    taux_change: Optional[float] = None
    taux_dd: Optional[float] = None  # percent, e.g. 20 for 20 %
    origine: Optional[str] = None
    marchandises: Optional[List[DUMCommodity]] = None
    notes: Optional[str] = None


class DUMUpdate(BaseModel):
    numero_connaisse: Optional[str] = None
    client_id: Optional[int] = None
    article_id: Optional[int] = None
    type_operation: Optional[str] = None
    regime_douanier: Optional[str] = None
    bureau_douane: Optional[str] = None
    declarant: Optional[str] = None
    importateur: Optional[str] = None
    marchandise: Optional[str] = None
    nomenclature: Optional[str] = None
    taux_dd: Optional[float] = None
    origine: Optional[str] = None
    marchandises: Optional[List[DUMCommodity]] = None
    poids_brut: Optional[float] = None
    poids_net: Optional[float] = None
    valeur_caf: Optional[float] = None
    statut: Optional[str] = None
    notes: Optional[str] = None


@router.get("/")
async def get_goods_declarations(
    type_operation: Optional[str] = Query(None),
    regime: Optional[str] = Query(None),
    statut: Optional[str] = Query(None),
    bureau: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    skip: int = 0,
    limit: int = 50,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Liste les déclarations uniques de marchandises (DUM)"""
    query = _scope_dum(db.query(DUM), DUM, current_user)

    if type_operation:
        query = query.filter(DUM.type_operation == type_operation)
    if regime:
        query = query.filter(DUM.regime_douanier.ilike(f"%{regime}%"))
    if statut:
        query = query.filter(DUM.statut == statut)
    if bureau:
        query = query.filter(DUM.bureau_douane.ilike(f"%{bureau}%"))
    if search:
        query = query.filter(
            or_(
                DUM.numero_dum.ilike(f"%{search}%"),
                DUM.declarant.ilike(f"%{search}%"),
                DUM.importateur.ilike(f"%{search}%"),
                DUM.marchandise.ilike(f"%{search}%"),
                DUM.nomenclature.ilike(f"%{search}%"),)
        )

    total = query.count()
    items = query.order_by(desc(DUM.date_depot), desc(DUM.id)).offset(skip).limit(limit).all()

    return {
        "total": total,
        "skip": skip,
        "limit": limit,
        "items": [
            {
                "id": d.id,
                "numero_dum": d.numero_dum,
                "numero_connaisse": d.numero_connaisse,
                "client_id": d.client_id,
                "article_id": d.article_id,
                "marchandises": d.marchandises_json,
                "liquidation": d.liquidation_json,
                "dossier_transit_id": d.dossier_transit_id,
                "type_operation": d.type_operation,
                "regime_douanier": d.regime_douanier,
                "bureau_douane": d.bureau_douane,
                "date_depot": d.date_depot.isoformat() if d.date_depot else None,
                "declarant": d.declarant,
                "importateur": d.importateur,
                "marchandise": d.marchandise,
                "nomenclature": d.nomenclature,
                "poids_brut": float(d.poids_brut) if d.poids_brut is not None else None,
                "valeur_caf": float(d.valeur_caf) if d.valeur_caf is not None else None,
                "valeur_douane_xaf": float(d.valeur_douane_xaf) if d.valeur_douane_xaf is not None else None,
                "droits_douane": float(d.droits_douane) if d.droits_douane is not None else None,
                "tva": float(d.tva) if d.tva is not None else None,
                "montant_total": float(d.montant_total) if d.montant_total is not None else None,
                "statut": d.statut,
                "reference_sydonia": d.reference_sydonia,
                "date_validation": d.date_validation.isoformat() if d.date_validation else None
            }
            for d in items
        ]
    }


@router.get("/stats")
async def get_goods_declarations_stats(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Statistiques consolidées des déclarations en douane"""
    base = _scope_dum(db.query(DUM), DUM, current_user)
    total_dum = base.with_entities(func.count(DUM.id)).scalar() or 0
    en_attente = base.with_entities(func.count(DUM.id)).filter(DUM.statut == "en_attente").scalar() or 0
    validees = base.with_entities(func.count(DUM.id)).filter(DUM.statut == "valide").scalar() or 0
    liquidees = base.with_entities(func.count(DUM.id)).filter(DUM.statut == "liquidé").scalar() or 0

    total_valeur_douane = base.with_entities(func.sum(DUM.valeur_douane_xaf)).scalar() or 0
    total_droits = base.with_entities(func.sum(DUM.droits_douane)).scalar() or 0
    total_tva = base.with_entities(func.sum(DUM.tva)).scalar() or 0
    total_recettes = base.with_entities(func.sum(DUM.montant_total)).scalar() or 0

    return {
        "total_declarations": total_dum,
        "en_attente": en_attente,
        "validees": validees,
        "liquidees": liquidees,
        "valeur_douane_totale_xaf": float(total_valeur_douane),
        "droits_douane_total_xaf": float(total_droits),
        "tva_douaniere_total_xaf": float(total_tva),
        "recettes_fiscales_totales_xaf": float(total_recettes)
    }


@router.post("/", status_code=status.HTTP_201_CREATED)
async def create_goods_declaration(
    payload: DUMCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Enregistre une nouvelle déclaration de marchandises DUM avec liquidation fiscale prédictive.

    La liquidation est calculée LOCALEMENT (estimation) : le document n'est ni
    déposé ni acquitté auprès de la DGD/SYDONIA  aucune référence SYDONIA
    n'est générée ici (la référence réelle vient du retour ASYCUDA du déclarant).
    """
    if payload.client_id is None:
        raise HTTPException(status_code=400, detail="Selectionnez le client proprietaire de la marchandise")
    if payload.article_id is None and not payload.marchandises:
        raise HTTPException(status_code=400, detail="Selectionnez un code article pour ce client")

    client_query = db.query(Client).filter(
        Client.id == payload.client_id,
        Client.is_active.is_(True),
    )
    if getattr(current_user, "company_id", None):
        client_query = client_query.filter(Client.company_id == current_user.company_id)
    if not client_query.first():
        raise HTTPException(status_code=400, detail="Client introuvable ou inactif dans cette organisation")

    input_lines = payload.marchandises or (
        [DUMCommodity(
            article_id=payload.article_id,
            nombre_colis=payload.nombre_colis,
            poids_brut=payload.poids_brut,
            poids_net=payload.poids_net,
            valeur_fob=payload.valeur_fob,
            valeur_caf=payload.valeur_caf,
            taux_dd=payload.taux_dd,
        )]
        if payload.article_id is not None and payload.valeur_caf is not None
        else []
    )
    if not input_lines:
        raise HTTPException(status_code=400, detail="Ajoutez au moins une marchandise avec une valeur_caf reelle")
    article_ids = {line.article_id for line in input_lines}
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
    first_line = input_lines[0]
    first_article = articles_by_id[first_line.article_id]
    if len(input_lines) == 1 and first_article.hs_code and payload.nomenclature and payload.nomenclature != first_article.hs_code:
        raise HTTPException(status_code=400, detail="Le code SH doit correspondre a la fiche article selectionnee")
    if not payload.marchandise:
        payload.marchandise = first_article.designation
    payload.nomenclature = first_article.hs_code or payload.nomenclature

    bl = None
    if payload.numero_connaisse:
        bl = _scope_dum(
            db.query(BSC).filter(BSC.numero_connaisse == payload.numero_connaisse.strip()),
            BSC,
            current_user,
        ).first()
        if bl is None:
            raise HTTPException(status_code=400, detail="Connaissement introuvable dans cette organisation")
        if bl.client_id is not None and payload.client_id != bl.client_id:
            raise HTTPException(status_code=400, detail="Le client ne correspond pas au connaissement")
        bl_article_ids = {
            line.get("article_id")
            for line in (bl.marchandises_json or [])
            if isinstance(line, dict) and line.get("article_id") is not None
        }
        if not bl_article_ids and bl.article_id is not None:
            bl_article_ids = {bl.article_id}
        if not article_ids.issubset(bl_article_ids):
            raise HTTPException(status_code=400, detail="Chaque article de la DUM doit figurer sur le connaissement")

 # Taux de change: celui saisi par le déclarant, sinon la référence BEAC
 # enregistrée en base. Aucun taux par défaut n'est inventé.
    taux_change = payload.taux_change
    if taux_change is not None and taux_change <= 0:
        raise HTTPException(status_code=400, detail="Le taux de change doit etre strictement positif")
    devise = (payload.devise or "USD").upper()
    if taux_change is None and devise == "XAF":
        taux_change = 1.0
    if taux_change is None:
        taux_query = db.query(TauxReferenceBEAC).filter(
            TauxReferenceBEAC.devise == devise,
            TauxReferenceBEAC.est_taux_officiel.is_(True),
            TauxReferenceBEAC.date_application <= date.today(),
        )
        if getattr(current_user, "company_id", None):
            taux_query = taux_query.filter(or_(
                TauxReferenceBEAC.company_id == current_user.company_id,
                TauxReferenceBEAC.company_id.is_(None),
            ))
        derniere_ref = (
            taux_query
            .order_by(desc(TauxReferenceBEAC.date_application))
            .first()
        )
        if derniere_ref and derniere_ref.taux_moyen:
            taux_change = float(derniere_ref.taux_moyen)
        else:
            raise HTTPException(
                status_code=400,
                detail=(
                    "taux_change obligatoire : aucun taux BEAC de référence enregistré "
                    "pour cette devise. Renseignez le taux officiel du jour (table "
                    "taux_reference_beac) ou passez taux_change dans la requête."
                ),)

 # Chaque ligne garde sa position SH et sa valeur CAF; les taxes sont calculees
 # separement puis consolidees, jamais au moyen d'un taux uniforme multi-articles.
    liquidation_lines = []
    persisted_lines = []
    for line in input_lines:
        article = articles_by_id[line.article_id]
        if article.hs_code and len(input_lines) == 1 and payload.nomenclature and payload.nomenclature != article.hs_code:
            raise HTTPException(status_code=400, detail="Le code SH doit correspondre a la fiche article selectionnee")
        if line.valeur_fob is not None and line.valeur_caf < line.valeur_fob:
            raise HTTPException(status_code=400, detail="La valeur CAF d'une marchandise ne peut etre inferieure a sa valeur FOB")
        line_liquidation = _calculate_dum_liquidation(
            db=db,
            valeur_caf=line.valeur_caf,
            taux_change=taux_change,
            code_sh=article.hs_code or (payload.nomenclature if len(input_lines) == 1 else None),
            taux_dd=line.taux_dd if line.taux_dd is not None else payload.taux_dd,
            origine=payload.origine,
            regime_douanier=payload.regime_douanier,
        )
        liquidation_lines.append({
            "article_id": article.id,
            "code": article.code,
            "designation": article.designation,
            "hs_code": article.hs_code,
            "valeur_fob": line.valeur_fob,
            "valeur_caf": line.valeur_caf,
            "liquidation": line_liquidation,
        })
        persisted_lines.append({
            **line.model_dump(),
            "code": article.code,
            "designation": article.designation,
            "hs_code": article.hs_code,
        })
    liquidation = _aggregate_dum_liquidations(liquidation_lines)
    val_caf = sum(line.valeur_caf for line in input_lines)
    total_fob = sum(line.valeur_fob or 0 for line in input_lines) if any(line.valeur_fob is not None for line in input_lines) else None
    total_gross = sum(line.poids_brut or 0 for line in input_lines) if any(line.poids_brut is not None for line in input_lines) else None
    total_net = sum(line.poids_net or 0 for line in input_lines) if any(line.poids_net is not None for line in input_lines) else None
    total_packages = sum(line.nombre_colis or 0 for line in input_lines) if any(line.nombre_colis is not None for line in input_lines) else None
    valeur_douane_xaf = liquidation["valeur_en_douane_xaf"]
    droits_douane = liquidation["droit_douane_dd"]
    tva = liquidation["tva_1925"]
    montant_total = liquidation["total_a_liquider_xaf"]

    dum = DUM(
        company_id=current_user.company_id,
        numero_dum=f"DUM-{datetime.now():%Y%m%d}-{uuid4().hex.upper()}",
        numero_connaisse=payload.numero_connaisse,
        client_id=payload.client_id,
        article_id=first_article.id,
        dossier_transit_id=payload.dossier_transit_id,
        type_operation=payload.type_operation,
        regime_douanier=payload.regime_douanier,
        bureau_douane=payload.bureau_douane,
        date_depot=payload.date_depot or date.today(),
        declarant=payload.declarant,
        numero_agrement=payload.numero_agrement,
        importateur=payload.importateur,
        numero_contribuable=payload.numero_contribuable,
        marchandise=payload.marchandise,
        marchandises_json=persisted_lines,
        nomenclature=payload.nomenclature,
        poids_brut=total_gross,
        poids_net=total_net,
        nombre_colis=total_packages,
        valeur_fob=total_fob,
        valeur_caf=val_caf,
        devise=devise,
        taux_change=taux_change,
        liquidation_json=liquidation,
        valeur_douane_xaf=valeur_douane_xaf,
        droits_douane=droits_douane,
        centimes_additionnels=None,
        tva=tva,
        timbre_usage=None,
        montant_total=montant_total,
        statut="en_attente",
        reference_sydonia=None,  # remplie au retour réel ASYCUDA/SYDONIA par le déclarant
        notes=payload.notes
    )

    db.add(dum)
    db.commit()
    db.refresh(dum)

    return {
        "message": "DUM enregistrée localement avec une liquidation ESTIMATIVE (non télétransmise à SYDONIA)",
        "id": dum.id,
        "numero_dum": dum.numero_dum,
        "estimation": True,
        "simulation_tarifaire": liquidation["simulation"],
        "liquidation": liquidation,
        "valeur_douane_xaf": float(dum.valeur_douane_xaf),
        "montant_total_taxes": float(dum.montant_total)
    }


@router.get("/{id}")
async def get_goods_declaration(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Détail d'une déclaration DUM et validations associées"""
    dum = _scope_dum(db.query(DUM).filter(DUM.id == id), DUM, current_user).first()
    if not dum:
        raise HTTPException(status_code=404, detail=f"Déclaration DUM #{id} non trouvée")

 # Validation éventuelle
    bvs = _scope_dum(db.query(BV).filter(BV.dum_id == dum.id), BV, current_user).all()

    return {
        "id": dum.id,
        "numero_dum": dum.numero_dum,
        "numero_connaisse": dum.numero_connaisse,
        "client_id": dum.client_id,
        "article_id": dum.article_id,
        "marchandises": dum.marchandises_json,
        "liquidation": dum.liquidation_json,
        "dossier_transit_id": dum.dossier_transit_id,
        "type_operation": dum.type_operation,
        "regime_douanier": dum.regime_douanier,
        "bureau_douane": dum.bureau_douane,
        "date_depot": dum.date_depot.isoformat() if dum.date_depot else None,
        "declarant": dum.declarant,
        "numero_agrement": dum.numero_agrement,
        "importateur": dum.importateur,
        "numero_contribuable": dum.numero_contribuable,
        "marchandise": dum.marchandise,
        "nomenclature": dum.nomenclature,
        "poids_brut": float(dum.poids_brut) if dum.poids_brut else None,
        "poids_net": float(dum.poids_net) if dum.poids_net else None,
        "nombre_colis": dum.nombre_colis,
        "valeur_fob": float(dum.valeur_fob) if dum.valeur_fob else None,
        "valeur_caf": float(dum.valeur_caf) if dum.valeur_caf else None,
        "devise": dum.devise,
        "taux_change": float(dum.taux_change) if dum.taux_change else None,
        "valeur_douane_xaf": float(dum.valeur_douane_xaf) if dum.valeur_douane_xaf else None,
        "droits_douane": float(dum.droits_douane) if dum.droits_douane else None,
        "centimes_additionnels": float(dum.centimes_additionnels) if dum.centimes_additionnels else None,
        "tva": float(dum.tva) if dum.tva else None,
        "timbre_usage": float(dum.timbre_usage) if dum.timbre_usage else None,
        "montant_total": float(dum.montant_total) if dum.montant_total else None,
        "statut": dum.statut,
        "date_validation": dum.date_validation.isoformat() if dum.date_validation else None,
        "date_liquidation": dum.date_liquidation.isoformat() if dum.date_liquidation else None,
        "agent_douane": dum.agent_douane,
        "reference_sydonia": dum.reference_sydonia,
        "notes": dum.notes,
        "validations": [
            {
                "id": bv.id,
                "numero_bv": bv.numero_bv,
                "validateur": bv.validateur,
                "resultat": bv.resultat,
                "date_validation": bv.date_validation.isoformat() if bv.date_validation else None
            }
            for bv in bvs
        ]
    }


@router.put("/{id}")
async def update_goods_declaration(
    id: int,
    payload: DUMUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Met à jour les données d'une déclaration DUM"""
    dum = _scope_dum(db.query(DUM).filter(DUM.id == id), DUM, current_user).first()
    if not dum:
        raise HTTPException(status_code=404, detail=f"Déclaration DUM #{id} non trouvée")

    data = payload.dict(exclude_unset=True)
    if "statut" in data:
        raise HTTPException(
            status_code=400,
            detail="Le statut de la DUM se modifie via les actions de validation/liquidation.",
        )
    line_fields = {
        "article_id", "nomenclature", "valeur_caf", "valeur_fob",
        "poids_brut", "poids_net", "nombre_colis",
    }
    if line_fields.intersection(data) and "marchandises" not in data:
        raise HTTPException(
            status_code=400,
            detail="Mettez a jour les champs article et les lignes marchandises ensemble.",
        )
    multi_lines_recalculated = False
    if "marchandises" in data:
        input_lines = [DUMCommodity(**line) for line in data.pop("marchandises")]
        if not input_lines:
            raise HTTPException(status_code=400, detail="Ajoutez au moins une marchandise a la DUM")
        article_ids = {line.article_id for line in input_lines}
        article_query = db.query(Article).filter(
            Article.id.in_(article_ids),
            Article.is_active.is_(True),
        )
        if getattr(current_user, "company_id", None):
            article_query = article_query.filter(Article.company_id == current_user.company_id)
        articles_by_id = {article.id: article for article in article_query.all()}
        if article_ids != set(articles_by_id):
            raise HTTPException(status_code=400, detail="Une ou plusieurs fiches article sont introuvables ou inactives")
        current_liquidation = dum.liquidation_json or {}
        previous_manual_rate = (
            float(current_liquidation["taux_dd"]) * 100
            if current_liquidation.get("source_taux") == "manuel"
            else None
        )
        line_liquidations = []
        normalized_lines = []
        for line in input_lines:
            article = articles_by_id[line.article_id]
            if line.valeur_fob is not None and line.valeur_caf < line.valeur_fob:
                raise HTTPException(status_code=400, detail="La valeur CAF d'une marchandise ne peut etre inferieure a sa valeur FOB")
            line_tax = _calculate_dum_liquidation(
                db=db,
                valeur_caf=line.valeur_caf,
                taux_change=float(dum.taux_change),
                code_sh=article.hs_code,
                taux_dd=line.taux_dd if line.taux_dd is not None else data.get("taux_dd", previous_manual_rate),
                origine=data.get("origine", current_liquidation.get("origine")),
                regime_douanier=data.get("regime_douanier", dum.regime_douanier),
            )
            line_liquidations.append({
                "article_id": article.id,
                "code": article.code,
                "hs_code": article.hs_code,
                "valeur_fob": line.valeur_fob,
                "valeur_caf": line.valeur_caf,
                "liquidation": line_tax,
            })
            normalized_lines.append({
                **line.model_dump(),
                "code": article.code,
                "designation": article.designation,
                "hs_code": article.hs_code,
            })
        first_article = articles_by_id[input_lines[0].article_id]
        total_caf = sum(line.valeur_caf for line in input_lines)
        total_fob = sum(line.valeur_fob or 0 for line in input_lines) if any(line.valeur_fob is not None for line in input_lines) else None
        total_gross = sum(line.poids_brut or 0 for line in input_lines) if any(line.poids_brut is not None for line in input_lines) else None
        total_net = sum(line.poids_net or 0 for line in input_lines) if any(line.poids_net is not None for line in input_lines) else None
        total_packages = sum(line.nombre_colis or 0 for line in input_lines) if any(line.nombre_colis is not None for line in input_lines) else None
        liquidation = _aggregate_dum_liquidations(line_liquidations)
        data.update({
            "article_id": first_article.id,
            "marchandise": first_article.designation,
            "nomenclature": first_article.hs_code,
            "marchandises_json": normalized_lines,
            "valeur_caf": total_caf,
            "valeur_fob": total_fob,
            "poids_brut": total_gross,
            "poids_net": total_net,
            "nombre_colis": total_packages,
            "liquidation_json": liquidation,
            "valeur_douane_xaf": liquidation["valeur_en_douane_xaf"],
            "droits_douane": liquidation["droit_douane_dd"],
            "tva": liquidation["tva_1925"],
            "montant_total": liquidation["total_a_liquider_xaf"],
            "centimes_additionnels": None,
            "timbre_usage": None,
        })
        data.pop("taux_dd", None)
        data.pop("origine", None)
        multi_lines_recalculated = True
    if "client_id" in data and data["client_id"] is not None:
        client_query = db.query(Client).filter(
            Client.id == data["client_id"], Client.is_active.is_(True))
        if getattr(current_user, "company_id", None):
            client_query = client_query.filter(Client.company_id == current_user.company_id)
        if not client_query.first():
            raise HTTPException(status_code=400, detail="Client introuvable ou inactif")
    if "article_id" in data and data["article_id"] is not None:
        article_query = db.query(Article).filter(
            Article.id == data["article_id"], Article.is_active.is_(True))
        if getattr(current_user, "company_id", None):
            article_query = article_query.filter(Article.company_id == current_user.company_id)
        if not article_query.first():
            raise HTTPException(status_code=400, detail="Article introuvable ou inactif")
    final_client_id = data.get("client_id", dum.client_id)
    final_article_id = data.get("article_id", dum.article_id)
    if (
        {"client_id", "article_id"}.intersection(data)
        and (final_client_id is None or final_article_id is None)
    ):
        raise HTTPException(
            status_code=400,
            detail="La DUM doit conserver ensemble son client et son code article.",
        )
    if (final_client_id is None) != (final_article_id is None):
        raise HTTPException(
            status_code=400,
            detail="La DUM exige un client et un code article ensemble")
    submitted_article_ids = {
        line.get("article_id")
        for line in (data.get("marchandises_json", dum.marchandises_json) or [])
        if isinstance(line, dict) and line.get("article_id") is not None
    }
    if not submitted_article_ids and final_article_id is not None:
        submitted_article_ids = {final_article_id}
    if final_client_id is not None:
        _validate_article_client_associations(
            db, final_client_id, submitted_article_ids)
    article = None
    if final_article_id is not None:
        article_query = db.query(Article).filter(
            Article.id == final_article_id,
            Article.is_active.is_(True),
        )
        if getattr(current_user, "company_id", None):
            article_query = article_query.filter(Article.company_id == current_user.company_id)
        article = article_query.first()
        if article is None:
            raise HTTPException(status_code=400, detail="Article introuvable ou inactif")
        if "nomenclature" in data and article.hs_code and data["nomenclature"] != article.hs_code:
            raise HTTPException(status_code=400, detail="Le code SH doit correspondre a la fiche article selectionnee")

    liquidation_fields = {"article_id", "nomenclature", "valeur_caf", "regime_douanier", "taux_dd", "origine"}
    if not multi_lines_recalculated and liquidation_fields.intersection(data):
        current_liquidation = dum.liquidation_json or {}
        next_caf = data.get("valeur_caf", dum.valeur_caf)
        if next_caf is None:
            raise HTTPException(status_code=400, detail="valeur_caf obligatoire pour recalculer la liquidation")
        previous_manual_rate = (
            float(current_liquidation["taux_dd"]) * 100
            if current_liquidation.get("source_taux") == "manuel"
            else None
        )
        next_rate = data.get("taux_dd", previous_manual_rate)
        next_code_sh = data.get(
            "nomenclature",
            article.hs_code if "article_id" in data and article is not None else dum.nomenclature,
        )
        next_regime = data.get("regime_douanier", dum.regime_douanier)
        next_origin = data.get("origine", current_liquidation.get("origine"))
        liquidation = _calculate_dum_liquidation(
            db=db,
            valeur_caf=float(next_caf),
            taux_change=float(dum.taux_change),
            code_sh=next_code_sh,
            taux_dd=next_rate,
            origine=next_origin,
            regime_douanier=next_regime,
        )
        valeur_douane_xaf = float(next_caf) * float(dum.taux_change)
        data.update({
            "liquidation_json": liquidation,
            "valeur_douane_xaf": valeur_douane_xaf,
            "droits_douane": liquidation["droit_douane_dd"],
            "tva": liquidation["tva_1925"],
            "montant_total": liquidation["total_a_liquider_xaf"],
            "centimes_additionnels": None,
            "timbre_usage": None,
        })
        if "article_id" in data and "nomenclature" not in data:
            data["nomenclature"] = next_code_sh
        data.pop("taux_dd", None)
        data.pop("origine", None)

    numero_connaisse = data.get("numero_connaisse", dum.numero_connaisse)
    if numero_connaisse:
        bl = _scope_dum(
            db.query(BSC).filter(BSC.numero_connaisse == numero_connaisse.strip()),
            BSC,
            current_user,
        ).first()
        if bl is None:
            raise HTTPException(status_code=400, detail="Connaissement introuvable")
        if bl.client_id is not None and final_client_id != bl.client_id:
            raise HTTPException(status_code=400, detail="Le client ne correspond pas au connaissement")
        dum_article_ids = {
            line.get("article_id")
            for line in (data.get("marchandises_json", dum.marchandises_json) or [])
            if isinstance(line, dict) and line.get("article_id") is not None
        }
        if not dum_article_ids and final_article_id is not None:
            dum_article_ids = {final_article_id}
        bl_article_ids = {
            line.get("article_id")
            for line in (bl.marchandises_json or [])
            if isinstance(line, dict) and line.get("article_id") is not None
        }
        if not bl_article_ids and bl.article_id is not None:
            bl_article_ids = {bl.article_id}
        if not dum_article_ids.issubset(bl_article_ids):
            raise HTTPException(status_code=400, detail="Chaque article de la DUM doit figurer sur le connaissement")
    for field, value in data.items():
        setattr(dum, field, value)

    dum.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(dum)

    return {"message": "Déclaration mise à jour avec succès", "id": dum.id}


@router.post("/{id}/liquidate")
async def liquidate_goods_declaration(
    id: int,
    agent_douane: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Liquide la déclaration en douane et passe le statut à 'liquidé'"""
    dum = _scope_dum(db.query(DUM).filter(DUM.id == id), DUM, current_user).first()
    if not dum:
        raise HTTPException(status_code=404, detail=f"Déclaration DUM #{id} non trouvée")

    dum.statut = "liquidé"
    dum.date_liquidation = date.today()
    dum.agent_douane = agent_douane or current_user.full_name or current_user.email
    dum.updated_at = datetime.utcnow()

    db.commit()
    return {
        "message": "DUM marquée comme liquidée localement; aucun paiement ni acquittement douanier n'est confirmé.",
        "id": dum.id,
        "numero_dum": dum.numero_dum,
        "statut": dum.statut,
        "montant_total_a_liquider_xaf": float(dum.montant_total)
    }


@router.delete("/{id}")
async def delete_goods_declaration(
    id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """Supprime une déclaration DUM"""
    dum = _scope_dum(db.query(DUM).filter(DUM.id == id), DUM, current_user).first()
    if not dum:
        raise HTTPException(status_code=404, detail=f"Déclaration DUM #{id} non trouvée")

    db.delete(dum)
    db.commit()
    return {"message": f"Déclaration DUM #{id} supprimée"}