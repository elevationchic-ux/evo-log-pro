from fastapi import HTTPException, status, Depends, Request
from sqlalchemy.orm import Session
from typing import Optional, List
from app.database import get_db
from app.models.organization import Organization
from app.models.user import User
from app.utils.rbac import get_current_user
from app.core.tenant_access import _normalize_modules

_WILDCARDS = {"*", "all"}


def _is_platform_admin(user: User) -> bool:
    return bool(getattr(user, "is_superuser", False)) or getattr(
        user, "effective_role_level", getattr(user, "role_level", 99)
    ) == 0


def _modules_grant(modules, module_key: str) -> bool:
    """Whitelist : ''/non configure = pas de restriction (convention
    can_access_module) ; '*' ou 'all' = tout ; sinon appartenance."""
    norm = _normalize_modules(modules)
    if not norm:
        return True
    return bool(norm & _WILDCARDS) or module_key in norm

class TenantContext:
    def __init__(self, organization: Optional[Organization], user: User):
        self.organization = organization
        self.organization_id = organization.id if organization else None
        self.user = user

async def get_current_tenant_context(
    request: Request,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
) -> TenantContext:
    """
    Extract and validate current tenant organization context.
    Superadmins can override tenant via X-Organization-ID header.
    """
    header_tenant_id = request.headers.get("X-Organization-ID")
    
    if _is_platform_admin(current_user) and header_tenant_id:
        try:
            tenant_id = int(header_tenant_id)
            org = db.query(Organization).filter(Organization.id == tenant_id).first()
            if not org:
                raise HTTPException(
                    status_code=status.HTTP_404_NOT_FOUND,
                    detail=f"Organization #{tenant_id} not found"
                )
            return TenantContext(organization=org, user=current_user)
        except ValueError:
            pass

 # Standard user: use user's assigned organization
    if not current_user.organization_id:
        if _is_platform_admin(current_user):
 # Superadmin without explicit organization header context
            return TenantContext(organization=None, user=current_user)
        
 # Fallback to default or first active organization for dev/legacy compatibility
        default_org = db.query(Organization).filter(Organization.is_active == True).first()
        if default_org:
            current_user.organization_id = default_org.id
            db.commit()
            return TenantContext(organization=default_org, user=current_user)

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="User is not associated with an active Organization tenant."
        )

    org = db.query(Organization).filter(Organization.id == current_user.organization_id).first()
    if not org or not org.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Organization account is suspended or inactive."
        )

    return TenantContext(organization=org, user=current_user)

def require_module_access(module_name: str):
    """
    Dependency verifying double-layer access control:
    Layer 1: Enabled for the Organization tenant by SuperAdmin
    Layer 2: Permitted for the User via RBAC / modules_allowed
    """
    async def _verify(context: TenantContext = Depends(get_current_tenant_context)):
        user = context.user
        org = context.organization

        if _is_platform_admin(user):
            return context

 # Layer 1 Check (Organization Level)
        module_key = str(module_name).strip().lower()
        if org and org.allowed_modules is not None:
            org_modules = _normalize_modules(org.allowed_modules)
            if org_modules and not (org_modules & _WILDCARDS) and module_key not in org_modules:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=f"Module '{module_name}' is not enabled for your Organization subscription plan."
                )

 # Layer 2 Check (User RBAC Level) — User n'a pas de colonne
 # modules_allowed (elle vit sur Role) : union des grants user+roles.
        granted = _normalize_modules(getattr(user, "modules_allowed", None))
        for role in (user.roles or []):
            granted |= _normalize_modules(getattr(role, "modules_allowed", None))

        if not granted or granted & _WILDCARDS or module_key in granted:
            return context

        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied to module '{module_name}' for current user permissions."
        )

    return _verify
