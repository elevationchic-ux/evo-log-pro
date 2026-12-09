"""Router FastAPI RBAC Multi-tenant EVO-LOG SaaS.

Securise : la liste des tenants (toutes entreprises) est reservee au
SuperAdmin ; la lecture des roles et le controle de permission sont reservés
aux administrateurs (level <= 1). Un endpoint de catalogue expose l'arborescence
domaine > module > sous-module > actions pour l'UI d'administration.
"""
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.services.rbac_service import RBACService
from app.schemas.rbac import PermissionCheckRequest, PermissionCheckResponse
from app.utils.rbac import require_company_admin, require_min_role_level, require_superadmin
from app.core.permission_catalog import build_catalog_tree
from app.models.user import User, Role, Permission

router = APIRouter()


class RolePermissionsPayload(BaseModel):
    codes: List[str]


def _load_editable_role(db: Session, role_id: int, current: User) -> Role:
    """Charge un role editables par l'admin courant et le verrouille au tenant."""
    role = db.query(Role).filter(Role.id == role_id).first()
    if not role:
        raise HTTPException(status_code=404, detail="Role introuvable")
 # Un admin entreprise ne touche ni aux roles d'une autre entreprise, ni aux
 # roles d'administration (level <= 1) pour eviter toute auto-escalade.
    if not current.is_superuser:
        if role.company_id not in (None, current.company_id):
            raise HTTPException(status_code=403, detail="Role hors de votre entreprise")
        if role.level is not None and role.level <= 1:
            raise HTTPException(status_code=403, detail="Role d'administration non modifiable")
    return role


# ── Arbre de permissions granulaires d'un role (UI d'administration) ──────────
@router.get("/roles/{role_id}/permissions", summary="Codes de permissions d'un role")
def get_role_permissions(
    role_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(require_company_admin),):
    role = _load_editable_role(db, role_id, current)
    return {
        "role_id": role.id,
        "role_name": role.name,
        "codes": sorted({p.code for p in (role.permissions or [])}),
    }


@router.put("/roles/{role_id}/permissions", summary="Remplacer les permissions d'un role")
def set_role_permissions(
    role_id: int,
    payload: RolePermissionsPayload,
    db: Session = Depends(get_db),
    current: User = Depends(require_company_admin),):
    role = _load_editable_role(db, role_id, current)
    wanted = {(c or "").strip() for c in payload.codes if (c or "").strip()}
    perms: List[Permission] = []
    for code in sorted(wanted):
        perm = db.query(Permission).filter(Permission.code == code).first()
        if not perm:
            module, sub_module, action = Permission.parse_code(code)
            perm = Permission(
                code=code, name=code, module=module,
                sub_module=sub_module, action=action, resource=sub_module,)
            db.add(perm)
            db.flush()
        perms.append(perm)
    role.permissions = perms
    db.commit()
    return {"role_id": role.id, "granted": len(perms), "codes": sorted(wanted)}



# ── Catalogue des permissions (lecture: admins) ──────────────────────────────
@router.get("/permissions/catalog", summary="Arborescence complete des permissions")
def permissions_catalog(_: User = Depends(require_min_role_level(2))):
    return build_catalog_tree()


# ── Tenants (SuperAdmin uniquement) ───────────────────────────────────────────
@router.get("/tenants", summary="Lister tous les tenants (SuperAdmin uniquement)")
def list_tenants(db: Session = Depends(get_db), _: User = Depends(require_superadmin)):
    return RBACService.get_all_tenants(db)


@router.get("/tenants/{tenant_id}/users", summary="Lister les utilisateurs d'un tenant")
def list_tenant_users(
    tenant_id: int,
    db: Session = Depends(get_db),
    current: User = Depends(require_company_admin),):
 # Un admin entreprise ne peut consulter que SON entreprise.
    if not current.is_superuser and current.company_id and current.company_id != tenant_id:
        return []
    return RBACService.get_users_by_tenant(db, tenant_id)


# ── Rôles ─────────────────────────────────────────────────────────────────────
@router.get("/roles", summary="Lister les roles disponibles avec leurs permissions")
def list_roles(
    db: Session = Depends(get_db),
    current: User = Depends(require_min_role_level(2)),):
    company_id: Optional[int] = None if current.is_superuser else current.company_id
    return RBACService.get_all_roles(db, company_id)


# ── Revue d'acces periodique (audit trimestriel) ──────────────────────────────
@router.get("/access-review", summary="Utilisateurs x permissions effectives (revue d'acces)")
def access_review(
    company_id: Optional[int] = None,
    db: Session = Depends(get_db),
    current: User = Depends(require_min_role_level(1)),):
    """Etat des lieux RBAC pour un tenant : chaque utilisateur actif avec ses
    roles, son niveau effectif et l'union de ses codes de permission
    (roles + accréditations valides). Les delegations sont une inheritance
    temporaire et ne sont PAS incluses dans les codes — voir /delegations.

    SuperAdmin : ``company_id`` optionnel (absent = tous les tenants).
    Admin entreprise : toujours epingle a sa propre entreprise.
    """
    if current.is_superuser:
        cid = company_id
    else:
        cid = current.company_id
        if company_id and company_id != cid:
            raise HTTPException(status_code=403, detail="Acces reserve a votre entreprise")

    from app.core.permissions import load_effective_permissions
    from app.services import delegation_service

    q = db.query(User).filter(User.is_active.is_(True))
    if cid:
        q = q.filter(User.company_id == cid)
    users = q.order_by(User.username).all()

    today_delegations = delegation_service.active_delegations(db)
    deleg_by_suppleant = {}
    for d in today_delegations:
        deleg_by_suppleant.setdefault(d.suppleant_id, []).append(d.titulaire_id)

    rows = []
    for u in users:
        codes = sorted(load_effective_permissions(u))
        rows.append({
            "id": u.id,
            "username": u.username,
            "email": u.email,
            "full_name": u.full_name,
            "company_id": u.company_id,
            "role_level": u.role_level,
            "effective_role_level": u.effective_role_level,
            "is_superuser": bool(u.is_superuser),
            "roles": sorted({r.name for r in (u.roles or [])}),
            "permissions": codes,
            "nb_permissions": len(codes),
            # Titulaires que cet utilisateur supplée aujourd'hui (heritage
            # temporaire effectif via require_perm — a verifier a la revue).
            "supplee_actuellement": deleg_by_suppleant.get(u.id, []),
        })
    return {
        "company_id": cid,
        "perimetre": "tous tenants" if cid is None else f"company_id={cid}",
        "total_utilisateurs": len(rows),
        "utilisateurs": rows,
    }


# ── Permissions ───────────────────────────────────────────────────────────────
@router.post("/permissions/check", response_model=PermissionCheckResponse, summary="Verifier si un utilisateur a une permission")
def check_permission(
    payload: PermissionCheckRequest,
    db: Session = Depends(get_db),
    current: User = Depends(require_company_admin),):
    """Evalue reellement une permission atomique pour un utilisateur donne."""
    return RBACService.check_permission(
        db=db,
        user_id=payload.user_id,
        tenant_id=payload.tenant_id,
        permission_code=payload.permission_code,)
