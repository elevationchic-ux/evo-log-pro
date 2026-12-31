"""Supply chain - vue consolidee de la chaine logistique.

Monte sous /api/v1/supply-chain. Lecture : pipeline par etape, KPIs
calcules sur donnees reelles, flux chronologique unifie.
Ecriture : commandes fournisseur manuelles (le CRUD n'existait que
pour le reapprovisionnement automatique, sous /magasin-avance).
"""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import can, require_perm
from app.models.user import User

router = APIRouter()


# ---------------------------------------------------------------------------
# Pilotage : pipeline + KPIs + flux (lecture seule, donnees reelles)
# ---------------------------------------------------------------------------

@router.get("/pipeline")
def get_pipeline(
    db: Session = Depends(get_db),
    _perm: User = Depends(require_perm("supply_chain.pilotage.read")),
):
    """Etat de chaque etape : achats, receptions, stock, demandes
    clients, transport, apres-vente - compteurs par statut reels."""
    from app.services.supply_chain_service import pipeline
    return {
        "success": True,
        "data": pipeline(
            db, inclure_nantissements=can(_perm, "magasin.nantissement.read")),
    }


@router.get("/kpis")
def get_kpis(
    db: Session = Depends(get_db),
    _perm: User = Depends(require_perm("supply_chain.pilotage.read")),
):
    """Indicateurs calcules ; un indicateur non calculable est absent
    ou null, jamais estime."""
    from app.services.supply_chain_service import kpis
    return {"success": True, "data": kpis(db)}


@router.get("/flux")
def get_flux(
    client_id: Optional[int] = Query(None),
    fournisseur_id: Optional[int] = Query(None),
    jours: int = Query(90, ge=1, le=365),
    limite: int = Query(300, ge=1, le=1000),
    db: Session = Depends(get_db),
    _perm: User = Depends(require_perm("supply_chain.pilotage.read")),
):
    """Chronologie unifiee des documents de la chaine (fournisseur ->
    reception -> demande client -> mission), filtres optionnels."""
    from app.services.supply_chain_service import flux
    return {"success": True,
            "data": flux(
                db, client_id=client_id, fournisseur_id=fournisseur_id,
                jours=jours, limite=limite,
                inclure_nantissements=can(_perm, "magasin.nantissement.read"))}


# ---------------------------------------------------------------------------
# Commandes fournisseur (CRUD manuel)
# ---------------------------------------------------------------------------

class LigneCommandeIn(BaseModel):
    stock_id: int = Field(gt=0)
    quantite_commandee: float = Field(gt=0, allow_inf_nan=False)
    prix_unitaire: Optional[float] = Field(default=None, ge=0, allow_inf_nan=False)


class CommandeCreate(BaseModel):
    fournisseur_id: int = Field(gt=0)
    lignes: List[LigneCommandeIn] = Field(min_length=1)
    date_livraison_prevue: Optional[date] = None
    devise: str = Field(default="XAF", min_length=1, max_length=10)
    mode_paiement: Optional[str] = None
    conditions_paiement: Optional[str] = None
    notes: Optional[str] = None


class AnnulationPayload(BaseModel):
    motif: Optional[str] = None


class RefusCommandePayload(BaseModel):
    motif: str = Field(min_length=1, max_length=2000)


@router.get("/commandes")
def lister_commandes(
    statut: Optional[str] = Query(None),
    fournisseur_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
    _perm: User = Depends(require_perm("supply_chain.commandes.read")),
):
    from app.services.supply_chain_service import lister_commandes as _lister
    rows = _lister(db, statut=statut, fournisseur_id=fournisseur_id)
    return {"success": True, "data": rows, "total": len(rows)}


@router.post("/commandes", status_code=201)
def creer_commande(
    payload: CommandeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("supply_chain.commandes.create")),
):
    from app.services.supply_chain_service import (
        creer_commande as _creer, SupplyChainError)
    try:
        data = _creer(
            db, fournisseur_id=payload.fournisseur_id,
            lignes=[l.model_dump() for l in payload.lignes],
            date_livraison_prevue=payload.date_livraison_prevue,
            devise=payload.devise, mode_paiement=payload.mode_paiement,
            conditions_paiement=payload.conditions_paiement,
            notes=payload.notes, user=current_user)
    except SupplyChainError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True, "data": data}


@router.post("/commandes/{commande_id}/approuver")
def approuver_commande(
    commande_id: int,
    db: Session = Depends(get_db),
    approbateur: User = Depends(require_perm("achats.commande.approve")),
):
    from app.services.supply_chain_service import (
        approuver_commande as _approuver, SupplyChainError)
    try:
        data = _approuver(db, commande_id, approbateur=approbateur)
    except SupplyChainError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True, "data": data}


@router.post("/commandes/{commande_id}/refuser")
def refuser_commande(
    commande_id: int,
    payload: RefusCommandePayload,
    db: Session = Depends(get_db),
    approbateur: User = Depends(require_perm("achats.commande.approve")),
):
    from app.services.supply_chain_service import (
        refuser_commande as _refuser, SupplyChainError)
    try:
        data = _refuser(
            db, commande_id, approbateur=approbateur, motif=payload.motif)
    except SupplyChainError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True, "data": data}


@router.get("/commandes/{commande_id}")
def detail_commande(
    commande_id: int,
    db: Session = Depends(get_db),
    _perm: User = Depends(require_perm("supply_chain.commandes.read")),
):
    from app.services.supply_chain_service import detail_commande as _detail
    data = _detail(db, commande_id)
    if not data:
        raise HTTPException(status_code=404, detail="Commande introuvable")
    return {"success": True, "data": data}


@router.post("/commandes/{commande_id}/annuler")
def annuler_commande(
    commande_id: int,
    payload: AnnulationPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("supply_chain.commandes.modify")),
):
    from app.services.supply_chain_service import (
        annuler_commande as _annuler, SupplyChainError)
    try:
        data = _annuler(db, commande_id, user=current_user, motif=payload.motif)
    except SupplyChainError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True, "data": data}
