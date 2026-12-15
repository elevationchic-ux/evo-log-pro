"""Paramètres fiscaux configurables par tenant.

Chaque clé possède une valeur par défaut officielle (barème CEMAC /
Cameroun) définie dans ``app/services/parametre_fiscal_service.py``.
Une ligne en base (company_id renseigné) surcharge le défaut pour ce
tenant ; company_id NULL = défaut global de la plateforme.
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, ForeignKey
from sqlalchemy.sql import func

from app.database import Base


class ParametreFiscal(Base):
    __tablename__ = "parametres_fiscaux"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=True, index=True)
    cle = Column(String(100), nullable=False, index=True)
    valeur = Column(Text, nullable=False)  # JSON (nombre, chaîne ou liste)
    libelle = Column(String(255), nullable=True)
    description = Column(Text, nullable=True)
    mis_a_jour_par = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())
