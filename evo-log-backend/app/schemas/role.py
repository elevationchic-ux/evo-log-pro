"""Pydantic schemas for Role management - Hierarchical RBAC"""
import json
from datetime import datetime
from typing import Optional, List
from pydantic import BaseModel, field_validator


def _parse_modules_allowed(value) -> List[str]:
    """La colonne ``roles.modules_allowed`` est un Text : JSON array
    (ecritures metier) ou CSV historique (seeds). On normalise en liste."""
    if value is None:
        return []
    if isinstance(value, list):
        return [str(m).strip() for m in value if str(m).strip()]
    if isinstance(value, str):
        text = value.strip()
        if not text:
            return []
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            parsed = None
        if isinstance(parsed, list):
            return [str(m).strip() for m in parsed if str(m).strip()]
        if isinstance(parsed, str):
            text = parsed
        return [p.strip() for p in text.split(",") if p.strip()]
    return [str(value)]


class RoleBase(BaseModel):
    name: str
    description: str
    level: int
    modules_allowed: List[str]

    @field_validator("modules_allowed", mode="before")
    @classmethod
    def _modules_allowed_to_list(cls, v):
        return _parse_modules_allowed(v)


class RoleCreate(RoleBase):
    company_id: Optional[int] = None


class RoleUpdate(BaseModel):
    description: Optional[str] = None
    modules_allowed: Optional[List[str]] = None
    is_active: Optional[bool] = None


class RoleResponse(RoleBase):
    id: int
    company_id: Optional[int] = None
    is_active: bool
    is_system: bool
    created_at: datetime
    updated_at: Optional[datetime] = None
    
    class Config:
        from_attributes = True


class UserRoleAssignment(BaseModel):
    user_id: int
    role_id: int


class UserWithRoles(BaseModel):
    id: int
    username: str
    email: str
    full_name: Optional[str] = None
    role_level: int
    company_id: Optional[int] = None
    department_id: Optional[int] = None
    roles: List[RoleResponse]
