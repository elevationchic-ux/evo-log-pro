"""Delegations / suppleance — service.

Regle metier : pendant la periode d'une delegation active, le suppléant
herite des permissions du titulaire. L'heritage est additif et consulte a
chaque ``require_perm`` : si l'utilisateur ne detient pas le droit, on
verifie s'il supplée un titulaire qui le detient.

Portee volontairement etroite : seuls les droits granulaires
(``require_perm``) sont delegues. Les gates de rang
(``require_min_role_level``, ``require_company_admin``...) et la
visibilite hierarchique (``visible_user_ids``) ne le sont PAS — un
suppléant agit avec les permissions du titulaire, pas avec son rang.
"""
from datetime import date
from typing import List, Optional

from sqlalchemy.orm import Session

from app.models.delegation import Delegation
from app.models.user import User


def _today() -> date:
    return date.today()


def active_delegations(
    db: Session,
    *,
    company_id: Optional[int] = None,
    user_id: Optional[int] = None,
    as_titulaire: bool = False,
    as_suppleant: bool = False,
    at: Optional[date] = None,
) -> List[Delegation]:
    """Delegations actives a la date ``at`` (defaut: aujourd'hui).

    ``user_id`` filtre sur titulaire OU suppleant selon les drapeaux ;
    sans drapeau, les deux sens sont accepts.
    """
    day = at or _today()
    q = db.query(Delegation).filter(
        Delegation.actif.is_(True),
        Delegation.date_debut <= day,
        Delegation.date_fin >= day,
    )
    if company_id is not None:
        q = q.filter(Delegation.company_id == company_id)
    if user_id is not None:
        from sqlalchemy import or_
        conds = []
        if as_titulaire or not as_suppleant:
            conds.append(Delegation.titulaire_id == user_id)
        if as_suppleant or not as_titulaire:
            conds.append(Delegation.suppleant_id == user_id)
        q = q.filter(or_(*conds))
    return q.order_by(Delegation.date_fin).all()


def delegated_can(db: Session, user: User, code: str) -> bool:
    """``True`` si ``user`` supplée un titulaire actif qui detient ``code``.

    Appele uniquement quand ``can(user, code)`` est faux — pas de recursion
    (``can`` ne consulte jamais les delegations).
    """
    if user is None or not getattr(user, "id", None):
        return False
    delegations = active_delegations(
        db, company_id=getattr(user, "company_id", None),
        user_id=user.id, as_suppleant=True)
    if not delegations:
        return False
    from app.core.permissions import can
    for d in delegations:
        titulaire = d.titulaire or db.get(User, d.titulaire_id)
        if titulaire is not None and can(titulaire, code):
            return True
    return False


def check_overlap(
    db: Session,
    titulaire_id: int,
    date_debut: date,
    date_fin: date,
    exclude_id: Optional[int] = None,
) -> bool:
    """``True`` si une delegation active du titulaire chevauche la periode."""
    q = db.query(Delegation).filter(
        Delegation.titulaire_id == titulaire_id,
        Delegation.actif.is_(True),
        Delegation.date_debut <= date_fin,
        Delegation.date_fin >= date_debut,
    )
    if exclude_id is not None:
        q = q.filter(Delegation.id != exclude_id)
    return q.first() is not None
