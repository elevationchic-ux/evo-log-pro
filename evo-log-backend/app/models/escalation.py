"""Moteur d'escalades generique — modeles.

Principe : une ``EscalationPolicy`` declare, par domaine metier et par
tenant, une echelle de paliers ``[{"role": "...", "delai_heures": N}]``.
Le service :mod:`app.services.escalation_service` scanne periodiquement les
entites "en retard" (ticket sans reponse, OT critique ouvert, conge en
attente, accident non instruit...) et cree des ``Escalation`` a chaque
palier franchi, en notifiant les utilisateurs portant le role cible.

``company_id NULL`` sur une policy = regle plateforme par defaut
(meme role que les roles systeme : partagee-NULL dans tenant_enforcement
serait desirable — la lecture policy se fait en explicite dans le service).
"""
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func

from app.core.database import Base


class EscalationPolicy(Base):
    """Regle d'escalade par domaine : paliers roles + delais cumules.

    ``paliers`` (JSON) : liste ordonnee d'etapes, ex.::

        [
          {"role": "CHEF_MAGASIN",      "delai_heures": 4},
          {"role": "DIRECTEUR_FINANCIER", "delai_heures": 24},
        ]

    Le délai du palier i est **cumule** depuis la date de creation de
    l'entite source : le palier 2 n'est atteint que si l'entite est
    toujours non traitee ``delai_1 + delai_2`` heures apres son origine.
    """
    __tablename__ = "escalation_policies"
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=True, index=True)

    id = Column(Integer, primary_key=True, index=True)
    domaine = Column(String(50), nullable=False, index=True)
 # cles du registre CHECKERS du service (support_ticket, ordre_maintenance...)
    libelle = Column(String(200))
    description = Column(Text)
    paliers = Column(JSON, nullable=False, default=list)
 # seuil optionnel : severite minimale declenchant l'escalade
 # ("basse"/"normale"/"haute"/"critique"/"mortel" — comparee par le service)
    severite_min = Column(String(20), default="normale")
    actif = Column(Boolean, default=True, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    escalations = relationship("Escalation", back_populates="policy")


class Escalation(Base):
    """Escalade materialisee sur une entite metier donnee.

    Une ligne par (domaine, entite, niveau) — contrainte unique =
    idempotence du scan (rejouer ne cree jamais de doublon).
    """
    __tablename__ = "escalations"
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=True, index=True)

    id = Column(Integer, primary_key=True, index=True)
    policy_id = Column(Integer, ForeignKey("escalation_policies.id"), nullable=True, index=True)
    domaine = Column(String(50), nullable=False, index=True)
    entite_type = Column(String(60), nullable=False)   # "support_ticket", "ordre_maintenance"...
    entite_id = Column(Integer, nullable=False)
    niveau = Column(Integer, nullable=False, default=1)
    role_cible = Column(String(80), nullable=False)    # nom du Role notifie a ce palier
    motif = Column(String(300))
    statut = Column(String(20), nullable=False, default="ouverte", index=True)
 # ouverte / prise_en_charge / resolue / annulee
    deadline_at = Column(DateTime(timezone=True))
    assigne_a = Column(Integer, ForeignKey("users.id"), nullable=True)
    notifie_le = Column(DateTime(timezone=True))
    resolved_at = Column(DateTime(timezone=True))
    resolved_by = Column(Integer, ForeignKey("users.id"), nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    policy = relationship("EscalationPolicy", back_populates="escalations")
    assigne = relationship("User", foreign_keys=[assigne_a])
    resolueur = relationship("User", foreign_keys=[resolved_by])
