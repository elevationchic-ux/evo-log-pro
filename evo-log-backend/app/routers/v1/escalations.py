"""Escalades — moteur generique transverse.

Lecture : tout utilisateur authentifie du tenant (module « escalades »
declare shared — un level 3 ne voit que les escalades ciblant ses roles).
Gestion (policies, scan, resolution) : role_level <= 2 ou superuser.
"""
from datetime import datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.escalation import Escalation, EscalationPolicy
from app.models.user import User
from app.services import escalation_service

router = APIRouter(tags=["Escalades"])


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------

class PalierIn(BaseModel):
    role: str = Field(..., min_length=1, max_length=80)
    delai_heures: float = Field(..., gt=0)


class PolicyIn(BaseModel):
    domaine: str = Field(..., min_length=2, max_length=50)
    libelle: Optional[str] = None
    description: Optional[str] = None
    paliers: List[PalierIn] = Field(..., min_length=1)
    severite_min: str = "normale"
    actif: bool = True


class PolicyOut(BaseModel):
    id: int
    company_id: Optional[int]
    domaine: str
    libelle: Optional[str]
    description: Optional[str]
    paliers: list
    severite_min: str
    actif: bool

    class Config:
        from_attributes = True


class EscalationOut(BaseModel):
    id: int
    company_id: Optional[int]
    domaine: str
    entite_type: str
    entite_id: int
    niveau: int
    role_cible: str
    motif: Optional[str]
    statut: str
    deadline_at: Optional[datetime]
    assigne_a: Optional[int]
    notifie_le: Optional[datetime]
    resolved_at: Optional[datetime]
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


class EscalationActionIn(BaseModel):
    commentaire: Optional[str] = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _require_manager(current_user: User = Depends(get_current_user)) -> User:
    """Gestion des escalades : niveau <= 2 (chef de departement+) ou superuser."""
    if getattr(current_user, "is_superuser", False):
        return current_user
    if getattr(current_user, "effective_role_level",
               getattr(current_user, "role_level", 99)) <= 2:
        return current_user
    raise HTTPException(status_code=status.HTTP_403_FORBIDDEN,
                        detail="Gestion des escalades reservee aux managers")


def _esc_scope_query(db: Session, user: User):
    """Level 3 : uniquement les escalades dont le role_cible est le sien."""
    q = db.query(Escalation)
    level = getattr(user, "effective_role_level",
                    getattr(user, "role_level", 99))
    if level >= 3 and not getattr(user, "is_superuser", False):
        roles = [r.name for r in (user.roles or [])]
        if roles:
            q = q.filter(Escalation.role_cible.in_(roles))
        else:
            q = q.filter(Escalation.id == -1)  # aucun role -> aucune escalade
    return q


# ---------------------------------------------------------------------------
# Policies
# ---------------------------------------------------------------------------

@router.get("/policies", response_model=List[PolicyOut])
def list_policies(
    actif_only: bool = True,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = db.query(EscalationPolicy)
    if current_user.company_id is not None:
        q = q.filter((EscalationPolicy.company_id == current_user.company_id) |
                     (EscalationPolicy.company_id.is_(None)))
    if actif_only:
        q = q.filter(EscalationPolicy.actif.is_(True))
    return q.order_by(EscalationPolicy.domaine).all()


@router.post("/policies", response_model=PolicyOut, status_code=status.HTTP_201_CREATED)
def create_policy(
    payload: PolicyIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_manager),
):
    if payload.domaine not in escalation_service.CHECKERS:
        raise HTTPException(status_code=400,
                            detail=f"Domaine inconnu : {payload.domaine}. "
                                   f"Disponibles : {sorted(escalation_service.CHECKERS)}")
    pol = EscalationPolicy(
        company_id=current_user.company_id,
        domaine=payload.domaine,
        libelle=payload.libelle,
        description=payload.description,
        paliers=[p.model_dump() for p in payload.paliers],
        severite_min=payload.severite_min,
        actif=payload.actif,
    )
    db.add(pol)
    db.commit()
    db.refresh(pol)
    return pol


@router.put("/policies/{policy_id}", response_model=PolicyOut)
def update_policy(
    policy_id: int,
    payload: PolicyIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_manager),
):
    pol = db.query(EscalationPolicy).filter(EscalationPolicy.id == policy_id).first()
    # company_id NULL = policy GLOBALE (tous tenants) : superuser uniquement.
    if not pol or (pol.company_id is None and not current_user.is_superuser) \
            or (pol.company_id is not None and pol.company_id != current_user.company_id
                and not current_user.is_superuser):
        raise HTTPException(status_code=404, detail="Policy introuvable")
    pol.domaine = payload.domaine
    pol.libelle = payload.libelle
    pol.description = payload.description
    pol.paliers = [p.model_dump() for p in payload.paliers]
    pol.severite_min = payload.severite_min
    pol.actif = payload.actif
    db.commit()
    db.refresh(pol)
    return pol


@router.delete("/policies/{policy_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_policy(
    policy_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_manager),
):
    pol = db.query(EscalationPolicy).filter(EscalationPolicy.id == policy_id).first()
    if not pol or (pol.company_id is None and not current_user.is_superuser) \
            or (pol.company_id is not None and pol.company_id != current_user.company_id
                and not current_user.is_superuser):
        raise HTTPException(status_code=404, detail="Policy introuvable")
    db.delete(pol)
    db.commit()


@router.post("/policies/defaults", status_code=status.HTTP_201_CREATED)
def install_defaults(
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_manager),
):
    """Installe le jeu de policies par defaut pour le tenant courant."""
    if current_user.company_id is None:
        raise HTTPException(status_code=400, detail="Aucune company dans le contexte")
    n = escalation_service.install_default_policies(db, current_user.company_id)
    db.commit()
    return {"installed": n}


# ---------------------------------------------------------------------------
# Escalades (dossiers)
# ---------------------------------------------------------------------------

@router.get("/", response_model=List[EscalationOut])
def list_escalations(
    domaine: Optional[str] = None,
    statut: Optional[str] = None,
    niveau_min: Optional[int] = None,
    limit: int = 200,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    q = _esc_scope_query(db, current_user)
    if domaine:
        q = q.filter(Escalation.domaine == domaine)
    if statut:
        q = q.filter(Escalation.statut == statut)
    if niveau_min:
        q = q.filter(Escalation.niveau >= niveau_min)
    return q.order_by(Escalation.created_at.desc()).limit(min(limit, 500)).all()


@router.get("/resume")
def resume(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Compteurs par domaine/statut pour le dashboard escalades."""
    from sqlalchemy import func
    base = _esc_scope_query(db, current_user).filter(Escalation.statut == "ouverte")
    rows = (base.with_entities(Escalation.domaine, func.count(Escalation.id))
            .group_by(Escalation.domaine).all())
    total = sum(c for _, c in rows)
    return {"ouvertes": total, "par_domaine": {d: c for d, c in rows}}


# NB : les codes escalades.* sont catalogues mais volontairement NON
# accordes aux roles (0 grant) — la gestion passe par _require_manager
# (role_level <= 2), coherent avec /policies et /scan. Un require_perm
# ici ouvrirait un trou : le module etant shared, le fallback
# can_access_module laisserait passer tout authentifie sans codes
# granulaires, et refuserait les managers granulaires.
@router.post("/{escalation_id}/prendre-en-charge", response_model=EscalationOut)
def prendre_en_charge(
    escalation_id: int,
    payload: EscalationActionIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_manager),
):
    esc = db.query(Escalation).filter(Escalation.id == escalation_id).first()
    if not esc:
        raise HTTPException(status_code=404, detail="Escalade introuvable")
    if esc.statut == "resolue":
        raise HTTPException(status_code=409, detail="Escalade deja resolue")
    esc.statut = "prise_en_charge"
    esc.assigne_a = current_user.id
    if payload.commentaire:
        esc.motif = f"{esc.motif or ''} | {payload.commentaire}"[:300]
    db.commit()
    db.refresh(esc)
    return esc


@router.post("/{escalation_id}/resoudre", response_model=EscalationOut)
def resoudre(
    escalation_id: int,
    payload: EscalationActionIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_manager),
):
    esc = db.query(Escalation).filter(Escalation.id == escalation_id).first()
    if not esc:
        raise HTTPException(status_code=404, detail="Escalade introuvable")
    if esc.statut == "resolue":
        return esc  # idempotent : re-resoudre ne reecrit pas l'historique
    esc.statut = "resolue"
    esc.resolved_at = datetime.utcnow()
    esc.resolved_by = current_user.id
    db.commit()
    db.refresh(esc)
    return esc


# ---------------------------------------------------------------------------
# Scan manuel
# ---------------------------------------------------------------------------

@router.post("/scan")
def scan(
    db: Session = Depends(get_db),
    current_user: User = Depends(_require_manager),
):
    """Lance un scan immediat pour le tenant courant (ou tous si superuser)."""
    if getattr(current_user, "is_superuser", False) and current_user.company_id is None:
        resultats = escalation_service.scan_all(db)
    else:
        resultats = [escalation_service.scan_company(db, current_user.company_id)]
    db.commit()
    alertes = escalation_service.flush_pending_alerts()
    return {"resultats": resultats, "alertes_externes": alertes}
