"""Delegations / suppleance — routeur.

CRUD reserve aux détenteurs de ``rh.delegation.*`` (ADMIN_RH via ``rh.*.*``,
admins entreprise via bypass). Tout utilisateur authentifie peut consulter
les delegations le concernant (``GET /mes``) — la lecture est en outre
delegable via le moteur ``require_perm``.
"""
from datetime import date
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_perm
from app.core.security import get_current_user
from app.models.delegation import Delegation
from app.models.user import User
from app.services import delegation_service

router = APIRouter(prefix="/delegations", tags=["Delegations"])


# ── Schemas ──────────────────────────────────────────────────────────────────

class DelegationCreate(BaseModel):
    titulaire_id: int
    suppleant_id: int
    date_debut: date
    date_fin: date
    motif: Optional[str] = None


class DelegationUpdate(BaseModel):
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None
    motif: Optional[str] = None
    actif: Optional[bool] = None


class DelegationOut(BaseModel):
    id: int
    titulaire_id: int
    titulaire_nom: Optional[str] = None
    suppleant_id: int
    suppleant_nom: Optional[str] = None
    date_debut: date
    date_fin: date
    motif: Optional[str] = None
    actif: bool
    created_at: Optional[str] = None

    class Config:
        from_attributes = True


def _out(d: Delegation) -> DelegationOut:
    def _nom(u):
        return (u.full_name or u.username) if u else None
    return DelegationOut(
        id=d.id, titulaire_id=d.titulaire_id, titulaire_nom=_nom(d.titulaire),
        suppleant_id=d.suppleant_id, suppleant_nom=_nom(d.suppleant),
        date_debut=d.date_debut, date_fin=d.date_fin, motif=d.motif,
        actif=bool(d.actif),
        created_at=d.created_at.isoformat() if d.created_at else None,
    )


def _get_or_404(db: Session, ident: int) -> Delegation:
    d = db.query(Delegation).filter(Delegation.id == ident).first()
    if not d:
        raise HTTPException(status_code=404, detail="Delegation introuvable")
    return d


def _check_users(db: Session, current: User, titulaire_id: int, suppleant_id: int):
    if titulaire_id == suppleant_id:
        raise HTTPException(status_code=422, detail="Titulaire et suppléant doivent être distincts")
    for uid in (titulaire_id, suppleant_id):
        u = db.get(User, uid)
        if not u or not u.is_active:
            raise HTTPException(status_code=404, detail=f"Utilisateur {uid} introuvable ou inactif")
        if current.company_id and u.company_id != current.company_id:
            raise HTTPException(status_code=403, detail="Utilisateur hors de votre entreprise")


# ── Endpoints ────────────────────────────────────────────────────────────────

@router.get("/mes", response_model=List[DelegationOut],
            summary="Mes delegations (en cours ou a venir)")
def mes_delegations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delegations ou l'utilisateur est titulaire OU suppléant."""
    q = db.query(Delegation).filter(
        Delegation.actif.is_(True),
        Delegation.date_fin >= date.today(),
    )
    from sqlalchemy import or_
    q = q.filter(or_(Delegation.titulaire_id == current_user.id,
                     Delegation.suppleant_id == current_user.id))
    return [_out(d) for d in q.order_by(Delegation.date_debut).all()]


@router.get("/", response_model=List[DelegationOut],
            summary="Liste des delegations du tenant")
def lister_delegations(
    actif: Optional[bool] = Query(None),
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("rh.delegation.read")),
):
    q = db.query(Delegation)
    if actif is not None:
        q = q.filter(Delegation.actif == actif)
    return [_out(d) for d in q.order_by(Delegation.date_debut.desc()).all()]


@router.post("/", response_model=DelegationOut, status_code=status.HTTP_201_CREATED,
             summary="Creer une delegation")
def creer_delegation(
    payload: DelegationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("rh.delegation.create")),
):
    if payload.date_fin < payload.date_debut:
        raise HTTPException(status_code=422, detail="date_fin anterieure a date_debut")
    _check_users(db, current_user, payload.titulaire_id, payload.suppleant_id)
    if delegation_service.check_overlap(
            db, payload.titulaire_id, payload.date_debut, payload.date_fin):
        raise HTTPException(
            status_code=409,
            detail="Une delegation active chevauche deja cette periode pour ce titulaire")
    d = Delegation(
        company_id=current_user.company_id,
        titulaire_id=payload.titulaire_id,
        suppleant_id=payload.suppleant_id,
        date_debut=payload.date_debut,
        date_fin=payload.date_fin,
        motif=payload.motif,
        actif=True,
        created_by=current_user.id,
    )
    db.add(d)
    db.commit()
    db.refresh(d)
    return _out(d)


@router.put("/{delegation_id}", response_model=DelegationOut,
            summary="Modifier une delegation")
def modifier_delegation(
    delegation_id: int,
    payload: DelegationUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("rh.delegation.modify")),
):
    d = _get_or_404(db, delegation_id)
    new_debut = payload.date_debut or d.date_debut
    new_fin = payload.date_fin or d.date_fin
    if new_fin < new_debut:
        raise HTTPException(status_code=422, detail="date_fin anterieure a date_debut")
    if delegation_service.check_overlap(
            db, d.titulaire_id, new_debut, new_fin, exclude_id=d.id):
        raise HTTPException(status_code=409, detail="Chevauchement avec une autre delegation active")
    for field in ("date_debut", "date_fin", "motif", "actif"):
        value = getattr(payload, field)
        if value is not None:
            setattr(d, field, value)
    db.commit()
    db.refresh(d)
    return _out(d)


@router.delete("/{delegation_id}", status_code=status.HTTP_204_NO_CONTENT,
               summary="Desactiver une delegation")
def supprimer_delegation(
    delegation_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("rh.delegation.modify")),
):
    """Soft-delete : la delegation est desactivee, jamais detruite (audit)."""
    d = _get_or_404(db, delegation_id)
    d.actif = False
    db.commit()
