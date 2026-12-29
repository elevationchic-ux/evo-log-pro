"""Pydantic schemas pour les accréditations et les acces partages."""
from datetime import datetime, date
from typing import List, Optional
from pydantic import BaseModel, Field


# ── Accreditation ─────────────────────────────────────────────────────────────
class AccreditationBase(BaseModel):
    libelle: str = Field(..., max_length=150)
    type: str = Field("permission", description="permission | scope")
    permission_code: Optional[str] = None
    perimetre_utilisateurs: List[int] = []
    module: Optional[str] = None
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None
    motif: Optional[str] = None


class AccreditationCreate(AccreditationBase):
    user_id: int
    code: Optional[str] = None
    statut: str = "actif"


class AccreditationUpdate(BaseModel):
    libelle: Optional[str] = None
    permission_code: Optional[str] = None
    perimetre_utilisateurs: Optional[List[int]] = None
    module: Optional[str] = None
    date_debut: Optional[date] = None
    date_fin: Optional[date] = None
    statut: Optional[str] = None
    motif: Optional[str] = None


class AccreditationResponse(AccreditationBase):
    id: int
    user_id: int
    company_id: Optional[int] = None
    code: Optional[str] = None
    statut: str
    octroye_par: Optional[int] = None
    created_at: Optional[datetime] = None
    valide_aujourdhui: bool = False
    expiree: bool = False

    class Config:
        from_attributes = True


class AgrementCreate(BaseModel):
    """Agrément daté : accès temporaire à un ensemble de modules /
    sous-modules (préfixes de codes de permission du catalogue).

    Chaque préfixe (``module`` ou ``module.sous_module`` ou code complet)
    devient une accréditation ``type=permission`` à code joker
    (``prefixe.*``) - l'expiration est automatique via ``est_valide()``.
    """
    user_id: int
    libelle: str = Field(..., max_length=150)
    prefixes: List[str] = Field(..., min_length=1,
                                description="Modules/sous-modules du catalogue, ex: acconage ou acconage.navire")
    date_debut: Optional[date] = None
    date_fin: date = Field(..., description="Fin de la période d'agrément (expiration automatique)")
    motif: Optional[str] = None


# ── SharedAccess (modules communs par entreprise) ─────────────────────────────
class SharedAccessCreate(BaseModel):
    module_key: str
    libelle: Optional[str] = None
    autorise_tous_utilisateurs: bool = True


class SharedAccessResponse(BaseModel):
    id: int
    company_id: int
    module_key: str
    libelle: Optional[str] = None
    autorise_tous_utilisateurs: bool

    class Config:
        from_attributes = True
