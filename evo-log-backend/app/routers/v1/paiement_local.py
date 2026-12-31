"""Cameroon Local Payment Router - Orange Money, MTN, Local Banks

SÉCURITÉ (2026-09 correction) : ces endpoints étaient publics (aucun
get_current_user)  quiconque pouvait tenter d'initier des paiements au nom
d'un tenant. Ils sont désormais authentifiés.

plus aucun 501 nu. Les demandes sont persistees (PaymentTransaction)
et, selon la configuration des gateways PAYMENT_ORANGE / PAYMENT_MTN /
PAYMENT_BANK, reellement remises au fournisseur (503 si non configure,
502 si le fournisseur rejette).
"""
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict, Field, model_validator
from typing import Any, Dict, Literal

from app.core.database import get_db
from app.core.permissions import require_perm
from app.models.tenant import Company
from app.models.user import User
from app.services.paiement_local import (
    PaiementLocalService,
    OrangeMoneyService,
    MTNMobileMoneyService,
    BanqueLocaleService,
    lister_paiements,
)

router = APIRouter()

class PaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    montant: float = Field(..., gt=0, allow_inf_nan=False)
    reference: str = Field(..., min_length=1, max_length=80)


class OrangeMoneyRequest(PaymentRequest):
    numero: str = Field(..., min_length=6, max_length=20)
    description: str = Field(..., min_length=1, max_length=255)


class MTNRequest(OrangeMoneyRequest):
    pass


class BankTransferRequest(PaymentRequest):
    banque: Literal["SG", "BICEC", "AFRILAND", "SCB", "ECOBANK", "BGFI"]
    compte: str = Field(..., min_length=5, max_length=64)
    beneficiaire: str = Field(..., min_length=1, max_length=150)
    motif: str = Field(..., min_length=1, max_length=255)


class GenericPaymentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    methode: Literal["ORANGE_MONEY", "MTN_MOBILE_MONEY", "VIREMENT"]
    donnees: Dict[str, Any]

    @model_validator(mode="after")
    def validate_method_data(self):
        schemas = {
            "ORANGE_MONEY": OrangeMoneyRequest,
            "MTN_MOBILE_MONEY": MTNRequest,
            "VIREMENT": BankTransferRequest,
        }
        self.donnees = schemas[self.methode](**self.donnees).model_dump()
        return self


def _payment_scope(user: User) -> Dict[str, int]:
    company_id = getattr(user, "company_id", None)
    organization_id = getattr(user, "organization_id", None)
    if company_id is None and organization_id is None:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Un rattachement entreprise ou organisation est requis pour les paiements.",
        )
    scope = {}
    if company_id is not None:
        scope["company_id"] = company_id
    if organization_id is not None:
        scope["organization_id"] = organization_id
    return scope


@router.post("/initier")
def initier_paiement(
    payload: GenericPaymentRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("tresorerie.mouvement.create"))
):
    """Preparer un paiement local : brouillon persiste, remise au fournisseur
    si sa gateway est configuree."""
    try:
        paiement = PaiementLocalService.choisir_methode_paiement(
            payload.methode,
            payload.donnees,
            db=db,
            **_payment_scope(current_user),
        )
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True, "data": paiement}


@router.get("/historique")
def historique_paiements(
    limit: int = Query(100, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("tresorerie.mouvement.read")),
):
    rows = lister_paiements(
        db,
        **_payment_scope(current_user),
        limit=limit,
        offset=offset,
    )
    return {"success": True, "data": rows}


@router.post("/orange-money")
def initier_orange_money(
    payload: OrangeMoneyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("tresorerie.mouvement.create"))
):
    """Demande Orange Money : persistee ; envoyee au fournisseur si configure."""
    try:
        paiement = OrangeMoneyService.initier_paiement(
            db=db,
            numero_orange=payload.numero,
            montant=payload.montant,
            reference=payload.reference,
            description=payload.description,
            **_payment_scope(current_user),)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True, "data": paiement}


@router.get("/orange-money/{reference}/verifier")
def verifier_orange_money(
    reference: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("tresorerie.mouvement.read"))
):
    """Statut : reponse fournisseur si gateway configuree, statut local sinon."""
    statut = OrangeMoneyService.verifier_paiement(db, reference, **_payment_scope(current_user))
    return {"success": True, "data": statut}


@router.post("/orange-money/{reference}/annuler")
def annuler_orange_money(
    reference: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("tresorerie.mouvement.modify"))
):
    """Revers fournisseur si configure ; annulation du brouillon local sinon."""
    resultat = OrangeMoneyService.annuler_paiement(db, reference, **_payment_scope(current_user))
    return {"success": True, "data": resultat}


@router.post("/mtn")
def initier_mtn(
    payload: MTNRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("tresorerie.mouvement.create"))
):
    """Demande MTN Mobile Money : persistee ; request-to-pay reel si configure."""
    try:
        paiement = MTNMobileMoneyService.initier_paiement(
            db=db,
            numero_mtn=payload.numero,
            montant=payload.montant,
            reference=payload.reference,
            description=payload.description,
            **_payment_scope(current_user),)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True, "data": paiement}


@router.get("/mtn/{reference}/verifier")
def verifier_mtn(
    reference: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("tresorerie.mouvement.read"))
):
    """Statut : reponse fournisseur si gateway configuree, statut local sinon."""
    statut = MTNMobileMoneyService.verifier_paiement(db, reference, **_payment_scope(current_user))
    return {"success": True, "data": statut}


@router.post("/mtn/{reference}/annuler")
def annuler_mtn(
    reference: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("tresorerie.mouvement.modify"))
):
    """Revers fournisseur si configure ; annulation du brouillon local sinon."""
    resultat = MTNMobileMoneyService.annuler_paiement(db, reference, **_payment_scope(current_user))
    return {"success": True, "data": resultat}


@router.post("/virement")
def initier_virement(
    payload: BankTransferRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("tresorerie.mouvement.create"))
):
    """Ordre de virement persiste ; remis a la banque si gateway configuree."""
    try:
        virement = BanqueLocaleService.initier_virement(
            db=db,
            code_banque=payload.banque,
            compte_bancaire=payload.compte,
            montant=payload.montant,
            beneficiaire=payload.beneficiaire,
            reference=payload.reference,
            motif=payload.motif,
            **_payment_scope(current_user),)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {"success": True, "data": virement}


@router.get("/virement/{reference}/verifier")
def verifier_virement(
    reference: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("tresorerie.mouvement.read"))
):
    """Statut du virement : connecteur bancaire si configure, sinon statut local."""
    statut = BanqueLocaleService.verifier_virement(db, reference, **_payment_scope(current_user))
    return {"success": True, "data": statut}


@router.get("/releve/{code_banque}/{compte}")
def releve_compte(
    code_banque: str,
    compte: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("tresorerie.mouvement.read"))
):
    """Releve de compte : 503 tant que le connecteur bancaire n'est pas declare
    (aucun solde invente), releve reel du fournisseur quand il l'est."""
    if code_banque not in BanqueLocaleService.BANKS:
        raise HTTPException(status_code=422, detail="Banque non prise en charge.")
    company_id = getattr(current_user, "company_id", None)
    if company_id is None:
        raise HTTPException(
            status_code=403,
            detail="Le relevé requiert une entreprise active avec un RIB enregistré.",
        )
    company = db.query(Company).filter(Company.id == company_id).first()
    if not company or not company.rib:
        raise HTTPException(
            status_code=403,
            detail="Aucun RIB de référence n'est enregistré pour cette entreprise.",
        )
    releve = BanqueLocaleService.get_releve_compte(
        db, code_banque, compte, expected_account=company.rib,
    )
    return {"success": True, "data": releve}


@router.get("/methodes")
def get_methodes_disponibles(
    current_user: User = Depends(require_perm("tresorerie.mouvement.read")),
):
    """Methodes disponibles + etat reel de configuration des gateways."""
    methodes = PaiementLocalService.get_methodes_disponibles()
    return {"success": True, "data": methodes}
