"""Customer Service - demandes de retrait client (magasinage / acconage / transport).

Workflow issu du besoin metier :

1. Le client (portail B2B) ou le customer service saisit une demande de
   retrait : code article, quantite, conditionnement, entrepot, navire
   (optionnel), vehicules (matricules - jamais de nom de chauffeur,
   il est variable et se renseigne a l'execution), choix camions
  societe ou vehicules du client.
2. La demande arrive **bloquee** (proforma) : le magasinier la voit
   dans ses listes mais ne peut pas l'executer.
3. Le customer service verifie que le client est « en regle »
   (aucune facture impayee) puis **valide** : la commande se debloque.
4. Le magasinier execute ligne par ligne : generation d'un bon de
   livraison avec matricules vehicules et cases de signature
   multi-parties (representant client, assureur client, representant
   fournisseur, representant societe, inspecteur SGS, assureur
   marchandise).

La traçabilité est conservee : qui a demande, qui a valide, qui a
rejete, qui a execute - les donnees ne sont jamais effacees.
"""
from sqlalchemy import (
    Column, Integer, String, Boolean, DateTime, ForeignKey, Text,
    Numeric, Date, UniqueConstraint,
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from app.core.database import Base


# Cycle de vie d'une demande de retrait.
RETRAIT_BLOQUEE = "bloquee"        # proforma : visible, non executable
RETRAIT_VALIDEE = "validee"        # customer service a verifie et debloque
RETRAIT_EN_EXECUTION = "en_execution"
RETRAIT_EXECUTEE = "executee"      # bon de livraison genere
RETRAIT_REJETEE = "rejetee"
RETRAIT_ANNULEE = "annulee"
RETRAIT_STATUTS = (
    RETRAIT_BLOQUEE, RETRAIT_VALIDEE, RETRAIT_EN_EXECUTION,
    RETRAIT_EXECUTEE, RETRAIT_REJETEE, RETRAIT_ANNULEE,
)

# Canaux de creation.
CANAL_PORTAIL_B2B = "portail_b2b"
CANAL_CUSTOMER_SERVICE = "customer_service"

# Roles de signature du bon de livraison (multi-parties, metier reel :
# assureur du client, representant du fournisseur, representant de la
# societe, inspecteur SGS, assureur marchandise).
SIGNATURES_BON_DE_LIVRAISON = [
    "representant_client",
    "assureur_client",
    "representant_fournisseur",
    "representant_societe",
    "inspecteur_sgs",
    "assureur_marchandise",
]


class DemandeRetrait(Base):
    """Demande de retrait de marchandise par un client."""
    __tablename__ = "demandes_retrait"
    __table_args__ = (
        UniqueConstraint("company_id", "reference", name="uix_demande_retrait_ref"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=True, index=True)

    reference = Column(String(50), nullable=False, index=True)

 # --- Marchandise / localisation ---
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False, index=True)
    article_id = Column(Integer, ForeignKey("articles.id"), nullable=False)
    quantite = Column(Numeric(15, 3), nullable=False)
    unite = Column(String(20), default="sacs")          # sacs / kg / tonnes
    conditionnement = Column(String(80))                # ex: "sac 25 kg"
    entrepot_id = Column(Integer, ForeignKey("entrepots.id"))
    navire_id = Column(Integer, ForeignKey("navires.id"))
    escale_id = Column(Integer, ForeignKey("escales.id"))

 # --- Transport de sortie ---
    use_camions_societe = Column(Boolean, default=False)
 # JSON [{"matricule": "LT-1234-A", "type": "camion", "quantite": 10}]
    vehicules = Column(Text)

 # Agent customer service assigné au dossier (file de travail).
    assigne_a = Column(Integer, ForeignKey("users.id"))

 # --- Workflow ---
    canal = Column(String(30), default=CANAL_CUSTOMER_SERVICE)
    statut = Column(String(20), default=RETRAIT_BLOQUEE, nullable=False, index=True)
    date_demande = Column(DateTime(timezone=True), server_default=func.now())

    demande_par = Column(Integer, ForeignKey("users.id"))
    valide_par = Column(Integer, ForeignKey("users.id"))
    date_validation = Column(DateTime(timezone=True))
    motif_validation = Column(Text)
    rejete_par = Column(Integer, ForeignKey("users.id"))
    date_rejet = Column(DateTime(timezone=True))
    motif_rejet = Column(Text)
    execute_par = Column(Integer, ForeignKey("users.id"))
    date_execution = Column(DateTime(timezone=True))

 # --- Bon de livraison genere a l'execution ---
    reference_bon = Column(String(50))
 # JSON : champs du BL + cases de signature vide a remplir
    bon_livraison = Column(Text)
    signatures = Column(Text)  # JSON {role: {nom, date}}

    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    client = relationship("Client", foreign_keys=[client_id])
    article = relationship("Article", foreign_keys=[article_id])
    entrepot = relationship("Entrepot", foreign_keys=[entrepot_id])
    navire = relationship("Navire", foreign_keys=[navire_id])
    assigne = relationship("User", foreign_keys=[assigne_a])


# Journal d'audit customer service : chaque transition d'un dossier
# (creation, assignation, validation, rejet, execution, signature,
# tarification, confirmation, mission, levee, resolution de
# reclamation) y laisse une ligne immuable - « on sait qui a fait
# quoi et quand », sans jamais ecraser l'historique.
class CSAction(Base):
    """Evenement horodate sur un dossier customer service."""
    __tablename__ = "cs_actions"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=True, index=True)

    entite_type = Column(String(30), nullable=False, index=True)
    # "demande_retrait" | "demande_transport" | "reclamation" | "nantissement"
    entite_id = Column(Integer, nullable=False, index=True)
    reference = Column(String(50))

    action = Column(String(60), nullable=False)   # creee, assignee, validee...
    details = Column(Text)                        # JSON libre (motif, statut cible...)

    user_id = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now(), index=True)

    user = relationship("User", foreign_keys=[user_id])


# Cycle de vie d'une demande de transport (besoin client : nb de
# camions, destination, periode ; le CS cause et tarife).
TRANSPORT_SOUMISE = "soumise"      # proforma : besoin declare, pas de prix
TRANSPORT_TARIFEE = "tarifee"      # le CS a fixe le prix (forfait)
TRANSPORT_CONFIRMEE = "confirmee"  # accord client / planification
TRANSPORT_ANNULEE = "annulee"
TRANSPORT_REFUSEE = "refusee"
TRANSPORT_STATUTS = (
    TRANSPORT_SOUMISE, TRANSPORT_TARIFEE, TRANSPORT_CONFIRMEE,
    TRANSPORT_ANNULEE, TRANSPORT_REFUSEE,
)


class DemandeTransport(Base):
    """Demande de transport declaree par un client (ex. client fidele
    du transport qui n'utilise pas les camions de la societe) ou saisie
    par le customer service en relais.

    Le besoin arrive ``soumise`` SANS prix : le customer service cause
    avec le client puis ``tarife`` (forfait ou grille) - le systeme ne
    produit jamais de tarif invente. ``confirmer`` engage la
    planification cote transport.
    """
    __tablename__ = "demandes_transport"
    __table_args__ = (
        UniqueConstraint("company_id", "reference", name="uix_demande_transport_ref"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=True, index=True)

    reference = Column(String(50), nullable=False, index=True)

 # --- Donneur d'ordre / marchandise ---
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False, index=True)
    article_id = Column(Integer, ForeignKey("articles.id"))
    quantite = Column(Numeric(15, 3))
    unite = Column(String(20), default="sacs")
    tonnage = Column(Numeric(15, 3))                        # tonnes

 # --- Besoin transport ---
    nb_camions = Column(Integer)
    type_camion = Column(String(50))                        # camion / grumier / semi...
    origine = Column(String(200))
    destination = Column(String(200))
    point_dechargement = Column(String(200))
    date_debut = Column(Date)
    date_fin = Column(Date)

 # --- Tarification (fixee par le CS, jamais inventee) ---
    mode_tarif = Column(String(30), default="forfait")      # forfait / au_km / a_justifier
    prix_forfait = Column(Numeric(15, 2))                   # FCFA, NULL tant que non tarife
    tarif_motif = Column(Text)                              # justification du CS

 # --- Workflow ---
    canal = Column(String(30), default=CANAL_CUSTOMER_SERVICE)
    statut = Column(String(20), default=TRANSPORT_SOUMISE, nullable=False, index=True)
    date_demande = Column(DateTime(timezone=True), server_default=func.now())

    demande_par = Column(Integer, ForeignKey("users.id"))
    tarif_par = Column(Integer, ForeignKey("users.id"))
    date_tarification = Column(DateTime(timezone=True))
    confirme_par = Column(Integer, ForeignKey("users.id"))
    date_confirmation = Column(DateTime(timezone=True))
    annule_par = Column(Integer, ForeignKey("users.id"))
    date_annulation = Column(DateTime(timezone=True))
    motif_annulation = Column(Text)
    refuse_par = Column(Integer, ForeignKey("users.id"))
    date_refus = Column(DateTime(timezone=True))
    motif_refus = Column(Text)

 # Planification : une fois confirmee, la demande est liee a une mission
 # reelle (transport) - creee ici ou rattachee si elle existe deja.
    mission_id = Column(Integer, ForeignKey("missions.id"))

 # Agent customer service assigné au dossier.
    assigne_a = Column(Integer, ForeignKey("users.id"))

    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    client = relationship("Client", foreign_keys=[client_id])
    article = relationship("Article", foreign_keys=[article_id])
    mission = relationship("Mission", foreign_keys=[mission_id])
    assigne = relationship("User", foreign_keys=[assigne_a])


# Nantissement (tierce detention) : la marchandise d'un client sans
# fonds est financee par une banque (ex. BGF) ; la quantite portee est
# « bloquee » dans le silo - elle ne peut pas etre retiree par le
# client tant que le financement n'est pas leve.
NANTISSEMENT_ACTIF = "actif"
NANTISSEMENT_LEVE = "leve"
NANTISSEMENT_STATUTS = (NANTISSEMENT_ACTIF, NANTISSEMENT_LEVE)


class Nantissement(Base):
    """Nantissement de stock (tierce detention / financement BGF).

    Le client (ex. groupe sans tresorerie) fait financer ses matieres
    premieres par la banque ; la quantite declaree est gelee dans le
    magasin (silo) : les demandes de retrait au-dela du disponible
    hors-nantissement sont refusees a l'execution.
    """
    __tablename__ = "nantissements"

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=True, index=True)

    reference = Column(String(50), nullable=False, index=True)

 # --- Marchandise bloquee (cle = code_article + entrepot, comme stocks) ---
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False, index=True)
    article_id = Column(Integer, ForeignKey("articles.id"))
    code_article = Column(String(50), nullable=False, index=True)
    designation = Column(String(200))
    entrepot_id = Column(Integer, ForeignKey("entrepots.id"))
    quantite_nantie = Column(Numeric(15, 3), nullable=False)
    unite = Column(String(20), default="sacs")

 # --- Financement ---
    financier = Column(String(200))               # ex. "BGF"
    reference_financement = Column(String(100))   # n° credit / convention
    montant_financement = Column(Numeric(15, 2))  # FCFA avances
    motif = Column(Text)

 # --- Cycle de vie ---
    statut = Column(String(20), default=NANTISSEMENT_ACTIF, nullable=False, index=True)
    date_nantissement = Column(DateTime(timezone=True), server_default=func.now())
    leve_par = Column(Integer, ForeignKey("users.id"))
    date_levee = Column(DateTime(timezone=True))
    motif_levee = Column(Text)

    notes = Column(Text)
    cree_par = Column(Integer, ForeignKey("users.id"))
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    client = relationship("Client", foreign_keys=[client_id])
    article = relationship("Article", foreign_keys=[article_id])


# Cycle de vie d'une reclamation client (avaries, manquants, retards,
# pertes - le nerf du customer service fret/transport).
RECL_DECLAREE = "declaree"
RECL_EN_INSTRUCTION = "en_instruction"
RECL_RESOLUE = "resolue"
RECL_CLOTUREE = "cloturee"
RECL_REFUSEE = "refusee"
RECL_STATUTS = (
    RECL_DECLAREE, RECL_EN_INSTRUCTION, RECL_RESOLUE,
    RECL_CLOTUREE, RECL_REFUSEE,
)

RECL_TYPES = ("avarie", "manquant", "retard", "perte", "dommage", "autre")
RECL_GRAVITES = ("basse", "normale", "haute", "critique")


class Reclamation(Base):
    """Reclamation client : degats, manquants, retards ou pertes sur une
    operation (retrait, transport, livraison).

    Le client declare (portail ou CS en relais) ; le CS instruit
    (``en_instruction``), puis ``resolue`` avec une resolution motivee et
    eventuellement un montant d'indemnite REELlement arrete - le systeme
    n'invente ni degat ni indemnite. ``cloturee`` apres accord des parties.
    """
    __tablename__ = "reclamations"
    __table_args__ = (
        UniqueConstraint("company_id", "reference", name="uix_reclamation_ref"),
    )

    id = Column(Integer, primary_key=True, index=True)
    company_id = Column(Integer, ForeignKey("companies.id"), nullable=True, index=True)

    reference = Column(String(50), nullable=False, index=True)

 # --- Objet du litige ---
    client_id = Column(Integer, ForeignKey("clients.id"), nullable=False, index=True)
    type_reclamation = Column(String(30), nullable=False)   # avarie/manquant/retard/perte/dommage/autre
    gravite = Column(String(20), default="normale", nullable=False)
    description = Column(Text, nullable=False)
    montant_reclame = Column(Numeric(15, 2))                # demande du client, NULL si non chiffree

 # --- Lien avec l'operation concernee (optionnel mais recommande) ---
    demande_retrait_id = Column(Integer, ForeignKey("demandes_retrait.id"))
    demande_transport_id = Column(Integer, ForeignKey("demandes_transport.id"))

 # --- Workflow ---
    statut = Column(String(20), default=RECL_DECLAREE, nullable=False, index=True)
    canal = Column(String(30), default="customer_service")
    assigne_a = Column(Integer, ForeignKey("users.id"))
    date_declaration = Column(DateTime(timezone=True), server_default=func.now())

    declare_par = Column(Integer, ForeignKey("users.id"))
    instruit_par = Column(Integer, ForeignKey("users.id"))
    date_instruction = Column(DateTime(timezone=True))
    resolu_par = Column(Integer, ForeignKey("users.id"))
    date_resolution = Column(DateTime(timezone=True))
    resolution = Column(Text)
    montant_indemnite = Column(Numeric(15, 2))              # arrete reel, NULL tant que non decide
    refuse_par = Column(Integer, ForeignKey("users.id"))
    date_refus = Column(DateTime(timezone=True))
    motif_refus = Column(Text)
    clos_par = Column(Integer, ForeignKey("users.id"))
    date_cloture = Column(DateTime(timezone=True))

    notes = Column(Text)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    client = relationship("Client", foreign_keys=[client_id])
    assigne = relationship("User", foreign_keys=[assigne_a])
    demande_retrait = relationship("DemandeRetrait", foreign_keys=[demande_retrait_id])
    demande_transport = relationship("DemandeTransport", foreign_keys=[demande_transport_id])
