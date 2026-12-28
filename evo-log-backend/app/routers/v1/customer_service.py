"""Customer Service - demandes de retrait client.

Workflow : creation (bloquee) -> verification solvabilite + validation
par le customer service -> execution magasin -> bon de livraison
multi-signataires. Monte sous /api/v1/customer-service.
"""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_perm
from app.core.security import get_current_user
from app.models.user import User
from app.services.customer_service_service import (
    CustomerServiceService, CustomerServiceError,
    DemandeTransportService, DemandeTransportError,
    NantissementService, NantissementError,
)

router = APIRouter(dependencies=[Depends(get_current_user)])


class VehiculeDemande(BaseModel):
    matricule: str
    type: str = "camion"
    quantite: Optional[float] = None


class DemandeRetraitCreate(BaseModel):
    client_id: int
    article_id: int
    quantite: float = Field(gt=0)
    unite: str = "sacs"
    conditionnement: Optional[str] = None
    entrepot_id: Optional[int] = None
    navire_id: Optional[int] = None
    escale_id: Optional[int] = None
    use_camions_societe: bool = False
    vehicules: List[VehiculeDemande] = []
    canal: str = "customer_service"
    notes: Optional[str] = None


class ValidationPayload(BaseModel):
    motif: Optional[str] = None


class RejetPayload(BaseModel):
    motif: str


class SignaturePayload(BaseModel):
    role: str
    nom_signataire: str


def _wrap(fn, *args, **kwargs):
    try:
        return {"success": True, "data": fn(*args, **kwargs)}
    except (CustomerServiceError, DemandeTransportError, NantissementError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/demandes-retrait", status_code=201)
def creer_demande(
    payload: DemandeRetraitCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("service_client.commandes.create")),
):
    """Cree une demande de retrait - entre toujours « bloquee »."""
    return _wrap(
        CustomerServiceService.creer_demande, db,
        client_id=payload.client_id,
        article_id=payload.article_id,
        quantite=payload.quantite,
        entrepot_id=payload.entrepot_id,
        unite=payload.unite,
        conditionnement=payload.conditionnement,
        navire_id=payload.navire_id,
        escale_id=payload.escale_id,
        use_camions_societe=payload.use_camions_societe,
        vehicules=[v.model_dump() for v in payload.vehicules],
        canal=payload.canal,
        notes=payload.notes,
        user=current_user,
    )


@router.get("/demandes-retrait")
def lister_demandes(
    _perm: User = Depends(require_perm("service_client.commandes.read")),
    code_article: Optional[str] = Query(None),
    date_debut: Optional[date] = Query(None),
    date_fin: Optional[date] = Query(None),
    navire_id: Optional[int] = Query(None),
    statut: Optional[str] = Query(None),
    client_id: Optional[int] = Query(None),
    db: Session = Depends(get_db),
):
    """Tableau des demandes : code article, client, matricules,
    tonnage et quantite - filtrable par dates et navire."""
    rows = CustomerServiceService.lister(
        db, code_article=code_article, date_debut=date_debut,
        date_fin=date_fin, navire_id=navire_id, statut=statut,
        client_id=client_id)
    return {"success": True, "data": rows, "total": len(rows)}


@router.get("/demandes-retrait/{demande_id}")
def detail_demande(demande_id: int, db: Session = Depends(get_db),
                   _perm: User = Depends(require_perm("service_client.commandes.read"))):
    d = CustomerServiceService.detail(db, demande_id)
    if not d:
        raise HTTPException(status_code=404, detail="Demande introuvable")
    return {"success": True, "data": d}


@router.get("/clients/{client_id}/solvabilite")
def solvabilite_client(client_id: int, db: Session = Depends(get_db),
                       _perm: User = Depends(require_perm("service_client.commandes.read"))):
    """Etat « en regle » du client (factures impayees, montant du)."""
    return {"success": True, "data":
            CustomerServiceService.verifier_client_en_regle(db, client_id)}


@router.post("/demandes-retrait/{demande_id}/valider")
def valider_demande(
    demande_id: int,
    payload: ValidationPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("service_client.commandes.approve")),
):
    """Verification CS : refuse si le client n'est pas en regle."""
    return _wrap(CustomerServiceService.valider, db, demande_id,
                 user=current_user, motif=payload.motif)


@router.post("/demandes-retrait/{demande_id}/rejeter")
def rejeter_demande(
    demande_id: int,
    payload: RejetPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("service_client.commandes.approve")),
):
    return _wrap(CustomerServiceService.rejeter, db, demande_id,
                 user=current_user, motif=payload.motif)


@router.post("/demandes-retrait/{demande_id}/annuler")
def annuler_demande(
    demande_id: int,
    payload: ValidationPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("service_client.commandes.modify")),
):
    return _wrap(CustomerServiceService.annuler, db, demande_id,
                 user=current_user, motif=payload.motif)


@router.post("/demandes-retrait/{demande_id}/executer")
def executer_demande(
    demande_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("service_client.commandes.modify")),
):
    """Execute la commande validee : genere le bon de livraison."""
    return _wrap(CustomerServiceService.executer, db, demande_id, user=current_user)


@router.post("/demandes-retrait/{demande_id}/signatures")
def signer_bon(
    demande_id: int,
    payload: SignaturePayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("service_client.commandes.modify")),
):
    """Pose une signature sur le bon de livraison (multi-parties)."""
    return _wrap(CustomerServiceService.signer, db, demande_id,
                 role=payload.role, nom_signataire=payload.nom_signataire,
                 user=current_user)


# ---------------------------------------------------------------------------
# Demandes de transport (besoin client : camions, destination, periode ;
# le customer service cause puis tarife - jamais de prix invente).
# ---------------------------------------------------------------------------

class DemandeTransportCreate(BaseModel):
    client_id: int
    nb_camions: Optional[int] = None
    type_camion: Optional[str] = None
    origine: Optional[str] = None
    destination: Optional[str] = None
    point_dechargement: Optional[str] = None
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None
    article_id: Optional[int] = None
    quantite: Optional[float] = None
    unite: str = "sacs"
    tonnage: Optional[float] = None
    canal: str = "customer_service"
    notes: Optional[str] = None


class TarificationPayload(BaseModel):
    prix_forfait: float = Field(ge=0)
    mode_tarif: str = "forfait"
    motif: Optional[str] = None


@router.post("/demandes-transport", status_code=201)
def creer_demande_transport(
    payload: DemandeTransportCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("service_client.transport.create")),
):
    """Declare un besoin de transport client (proforma, sans prix)."""
    return _wrap(DemandeTransportService.creer_demande, db,
                 client_id=payload.client_id, nb_camions=payload.nb_camions,
                 type_camion=payload.type_camion, origine=payload.origine,
                 destination=payload.destination,
                 point_dechargement=payload.point_dechargement,
                 date_debut=payload.date_debut, date_fin=payload.date_fin,
                 article_id=payload.article_id, quantite=payload.quantite,
                 unite=payload.unite, tonnage=payload.tonnage,
                 canal=payload.canal, notes=payload.notes, user=current_user)


@router.get("/demandes-transport")
def lister_demandes_transport(
    client_id: Optional[int] = Query(None),
    statut: Optional[str] = Query(None),
    canal: Optional[str] = Query(None),
    date_debut: Optional[date] = Query(None),
    date_fin: Optional[date] = Query(None),
    db: Session = Depends(get_db),
    _perm: User = Depends(require_perm("service_client.transport.read")),
):
    rows = DemandeTransportService.lister(
        db, client_id=client_id, statut=statut, canal=canal,
        date_debut=date_debut, date_fin=date_fin)
    return {"success": True, "data": rows, "total": len(rows)}


@router.get("/demandes-transport/{demande_id}")
def detail_demande_transport(
    demande_id: int,
    db: Session = Depends(get_db),
    _perm: User = Depends(require_perm("service_client.transport.read")),
):
    data = DemandeTransportService.detail(db, demande_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Demande de transport introuvable")
    return {"success": True, "data": data}


@router.post("/demandes-transport/{demande_id}/tarifer")
def tarifer_demande_transport(
    demande_id: int,
    payload: TarificationPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("service_client.transport.approve")),
):
    """Le customer service fixe le tarif (forfait) apres concertation."""
    return _wrap(DemandeTransportService.tarifer, db, demande_id,
                 user=current_user, prix_forfait=payload.prix_forfait,
                 mode_tarif=payload.mode_tarif, motif=payload.motif)


@router.post("/demandes-transport/{demande_id}/confirmer")
def confirmer_demande_transport(
    demande_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("service_client.transport.approve")),
):
    """Confirme la demande tariffée (accord client / planification)."""
    return _wrap(DemandeTransportService.confirmer, db, demande_id, user=current_user)


@router.post("/demandes-transport/{demande_id}/refuser")
def refuser_demande_transport(
    demande_id: int,
    payload: RejetPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("service_client.transport.approve")),
):
    """Refuse la demande - motif obligatoire."""
    return _wrap(DemandeTransportService.refuser, db, demande_id,
                 user=current_user, motif=payload.motif)


@router.post("/demandes-transport/{demande_id}/annuler")
def annuler_demande_transport(
    demande_id: int,
    payload: ValidationPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("service_client.transport.modify")),
):
    return _wrap(DemandeTransportService.annuler, db, demande_id,
                 user=current_user, motif=payload.motif)


class MissionPayload(BaseModel):
    mission_id: Optional[int] = None
    camion_id: Optional[int] = None
    conducteur_id: Optional[int] = None


@router.post("/demandes-transport/{demande_id}/mission")
def planifier_demande_transport(
    demande_id: int,
    payload: MissionPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("service_client.transport.modify")),
):
    """Lie la demande confirmee a une mission : creee depuis la demande
    ou rattachee a une mission existante (mission_id)."""
    return _wrap(DemandeTransportService.lier_mission, db, demande_id,
                 user=current_user, mission_id=payload.mission_id,
                 camion_id=payload.camion_id, conducteur_id=payload.conducteur_id)


# ---------------------------------------------------------------------------
# Nantissements (tierce detention / financement BGF) : la quantite portee
# est gelee dans le silo tant que le financement n'est pas leve.
# ---------------------------------------------------------------------------

class NantissementCreate(BaseModel):
    client_id: int
    code_article: str
    quantite_nantie: float = Field(gt=0)
    article_id: Optional[int] = None
    designation: Optional[str] = None
    entrepot_id: Optional[int] = None
    unite: str = "sacs"
    financier: Optional[str] = None
    reference_financement: Optional[str] = None
    montant_financement: Optional[float] = None
    motif: Optional[str] = None
    notes: Optional[str] = None


class LeverPayload(BaseModel):
    motif: Optional[str] = None


@router.post("/nantissements", status_code=201)
def creer_nantissement(
    payload: NantissementCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("magasin.nantissement.create")),
):
    """Declare un nantissement : la quantite est gelee dans le silo."""
    return _wrap(NantissementService.creer, db,
                 client_id=payload.client_id, code_article=payload.code_article,
                 quantite_nantie=payload.quantite_nantie,
                 article_id=payload.article_id, designation=payload.designation,
                 entrepot_id=payload.entrepot_id, unite=payload.unite,
                 financier=payload.financier,
                 reference_financement=payload.reference_financement,
                 montant_financement=payload.montant_financement,
                 motif=payload.motif, notes=payload.notes, user=current_user)


@router.get("/nantissements")
def lister_nantissements(
    client_id: Optional[int] = Query(None),
    code_article: Optional[str] = Query(None),
    entrepot_id: Optional[int] = Query(None),
    statut: Optional[str] = Query(None),
    db: Session = Depends(get_db),
    _perm: User = Depends(require_perm("magasin.nantissement.read")),
):
    rows = NantissementService.lister(
        db, client_id=client_id, code_article=code_article,
        entrepot_id=entrepot_id, statut=statut)
    return {"success": True, "data": rows, "total": len(rows)}


@router.get("/nantissements/{nantissement_id}")
def detail_nantissement(
    nantissement_id: int,
    db: Session = Depends(get_db),
    _perm: User = Depends(require_perm("magasin.nantissement.read")),
):
    data = NantissementService.detail(db, nantissement_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Nantissement introuvable")
    return {"success": True, "data": data}


@router.post("/nantissements/{nantissement_id}/lever")
def lever_nantissement(
    nantissement_id: int,
    payload: LeverPayload,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("magasin.nantissement.approve")),
):
    """Leve le nantissement : la marchandise redevient retirable."""
    return _wrap(NantissementService.lever, db, nantissement_id,
                 user=current_user, motif=payload.motif)
