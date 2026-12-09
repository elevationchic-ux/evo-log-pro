"""Delegations / suppleance — modeles.

Une ``Delegation`` autorise un utilisateur (``suppleant``) a exercer, pendant
une periode donnee, les permissions du ``titulaire`` absent. Le moteur est
additif : le titulaire conserve ses acces, le suppleant herite des droits du
titulaire via le repli de :func:`app.core.permissions.require_perm`.

Perimetre : strictement intra-entreprise (``company_id`` obligatoire,
filtre tenant standard).
"""
from sqlalchemy import Column, Integer, String, Text, Date, DateTime, Boolean, ForeignKey
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class Delegation(Base):
    """Suppléance temporaire : le suppléant agit pour le titulaire."""
    __tablename__ = "delegations"
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=False, index=True)

    id = Column(Integer, primary_key=True, index=True)
    titulaire_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    suppleant_id = Column(Integer, ForeignKey("users.id"), nullable=False, index=True)
    date_debut = Column(Date, nullable=False)
    date_fin = Column(Date, nullable=False)
    motif = Column(Text)
    actif = Column(Boolean, default=True, nullable=False)
    created_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    titulaire = relationship("User", foreign_keys=[titulaire_id])
    suppleant = relationship("User", foreign_keys=[suppleant_id])
    createur = relationship("User", foreign_keys=[created_by])
