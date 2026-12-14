"""
Router Annuaire des Prestataires & Sous-traitants
Strictement restreint aux Départements Achats, Logistique & Direction.
"""
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from typing import List, Optional
from pydantic import BaseModel
from datetime import datetime

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.user import User
from app.models.prestataire import Prestataire, DemandeCotation
from app.utils.rbac import require_superadmin

router = APIRouter()

# Rôles autorisés pour le département Achats & Direction
AUTHORIZED_PURCHASE_ROLES = {
    "SUPER_ADMIN", "ADMIN", "ACHATS", "DIRECTEUR_TRANSPORT", "CHEF_PARC", "MANAGER", "DAF"
}


def resolve_current_user(
    identity: object = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> User:
    if isinstance(identity, User):
        return identity
    user = None
    if isinstance(identity, str) and identity.isdigit():
        user = db.query(User).filter(User.id == int(identity)).first()
    if not user:
        user = db.query(User).filter((User.username == str(identity)) | (User.email == str(identity))).first()
    if not user:
        raise HTTPException(status_code=401, detail="Utilisateur non authentifié")
    return user


def require_purchase_access(current_user: User = Depends(resolve_current_user)) -> User:
    """Vérifie que l'utilisateur appartient au département Achats, Direction ou SuperAdmin"""
    if current_user.is_superuser:
        return current_user

    user_roles = [r.name.upper() for r in current_user.roles] if hasattr(current_user, "roles") and current_user.roles else []
    
 # Vérification par rôle ou module
    has_access = any(r in AUTHORIZED_PURCHASE_ROLES for r in user_roles)
    if not has_access:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès Restreint : Seul le département Achats, Logistique et la Direction peuvent accéder à l'Annuaire des Prestataires."
        )
    return current_user


# Schemas Pydantic
class PrestataireOut(BaseModel):
    id: int
    company_id: Optional[int]
    code: str
    raison_sociale: str
    sigle: Optional[str]
    specialite: str
    tax_id: Optional[str]
    rccm: Optional[str]
    agrement_portuaire: Optional[str]
    est_homologue: bool
    statut_agrement: str
    ville: str
    zone_portuaire: Optional[str]
    adresse: Optional[str]
    contact_nom: Optional[str]
    contact_telephone: str
    contact_email: Optional[str]
    telephone_astreinte_24h: Optional[str]
    note_globale: float
    nb_missions_realisees: int
    taux_ponctualite: float
    taux_conformite_qhse: float
    devise: str
    taux_journalier_indicatif: Optional[float]
    conditions_reglement: str
    observations: Optional[str]
    est_actif: bool

    class Config:
        from_attributes = True


class PrestataireCreate(BaseModel):
    raison_sociale: str
    sigle: Optional[str] = None
    specialite: str
    tax_id: Optional[str] = None
    rccm: Optional[str] = None
    agrement_portuaire: Optional[str] = None
    ville: str = "Douala"
    zone_portuaire: Optional[str] = None
    adresse: Optional[str] = None
    contact_nom: Optional[str] = None
    contact_telephone: str
    contact_email: Optional[str] = None
    telephone_astreinte_24h: Optional[str] = None
    taux_journalier_indicatif: Optional[float] = None
    conditions_reglement: Optional[str] = "Virement 30j fin de mois"
    observations: Optional[str] = None


class CotationCreate(BaseModel):
    prestataire_id: int
    titre_besoin: str
    description_besoin: str
    urgence: Optional[str] = "NORMALE"
    date_intervention_souhaitee: Optional[str] = None
    lieu_intervention: str
    budget_max_estime: Optional[float] = None


class CotationOut(BaseModel):
    id: int
    numero_dossier: str
    titre_besoin: str
    description_besoin: str
    urgence: str
    date_intervention_souhaitee: Optional[str] = None
    lieu_intervention: str
    statut: str
    budget_max_estime: Optional[float]
    reponse_montant: Optional[float] = None
    commentaires_prestataire: Optional[str] = None
    prestataire_id: Optional[int] = None
    prestataire_nom: Optional[str] = None
    created_at: Optional[datetime]

    class Config:
        from_attributes = True


def _cotation_out(c: DemandeCotation) -> "CotationOut":
    """Sérialise une demande de cotation en enrichissant le nom du
    prestataire (relation ORM) - le registre achats doit afficher à qui la
    consultation a été transmise, pas un identifiant nu."""
    out = CotationOut.model_validate(c)
    out.prestataire_nom = c.prestataire.raison_sociale if c.prestataire else None
    return out


@router.get("", response_model=List[PrestataireOut])
def get_prestataires(
    specialite: Optional[str] = None,
    ville: Optional[str] = None,
    q: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_purchase_access)
):
    """Liste tous les prestataires agréés et homologués avec filtres multi-critères"""
    query = db.query(Prestataire).filter(Prestataire.est_actif == True)

 # Isolation multi-tenant (sauf superuser qui voit tout le catalogue)
    if not current_user.is_superuser and current_user.company_id is not None:
        query = query.filter((Prestataire.company_id == current_user.company_id) | (Prestataire.company_id.is_(None)))

    if specialite and specialite != "ALL":
        query = query.filter(Prestataire.specialite == specialite)

    if ville and ville != "ALL":
        query = query.filter(Prestataire.ville == ville)

    if q:
        search_pattern = f"%{q.strip()}%"
        query = query.filter(
            (Prestataire.raison_sociale.ilike(search_pattern)) |
            (Prestataire.specialite.ilike(search_pattern)) |
            (Prestataire.contact_nom.ilike(search_pattern)) |
            (Prestataire.agrement_portuaire.ilike(search_pattern))
        )

    return query.order_by(Prestataire.note_globale.desc()).all()


@router.post("", response_model=PrestataireOut, status_code=status.HTTP_201_CREATED)
def creer_prestataire(
    data: PrestataireCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_superadmin),):
    """Enregistre et référence un nouveau prestataire agréé dans l'annuaire.

    Ecriture reservee au Super Administrateur CADC : l'annuaire des prestataires
    est une ressource plateforme que lui seul alimente (les entreprises et leurs
    departements Achats consultent l'annuaire et soumettent des cotations, mais
    n'ajoutent pas de prestataires). La console CADC propose le CRUD complet.
    """
    import random
    code = f"PREST-{data.specialite[:3].upper()}-{random.randint(1000, 9999)}"
    
    prestataire = Prestataire(
        company_id=current_user.company_id if not current_user.is_superuser else None,
        code=code,
        raison_sociale=data.raison_sociale,
        sigle=data.sigle,
        specialite=data.specialite,
        tax_id=data.tax_id,
        rccm=data.rccm,
        agrement_portuaire=data.agrement_portuaire,
        ville=data.ville,
        zone_portuaire=data.zone_portuaire,
        adresse=data.adresse,
        contact_nom=data.contact_nom,
        contact_telephone=data.contact_telephone,
        contact_email=data.contact_email,
        telephone_astreinte_24h=data.telephone_astreinte_24h,
        taux_journalier_indicatif=data.taux_journalier_indicatif,
        conditions_reglement=data.conditions_reglement or "Virement 30j fin de mois",
        observations=data.observations,
        est_homologue=True,
        statut_agrement="VALIDE",
        note_globale=4.5
    )
    db.add(prestataire)
    db.commit()
    db.refresh(prestataire)
    return prestataire


@router.post("/cotations", response_model=CotationOut, status_code=status.HTTP_201_CREATED)
def soumettre_demande_cotation(
    data: CotationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_purchase_access)
):
    """Émet une demande de devis officielle transmise directement au prestataire sélectionné"""
    import random
    numero_dossier = f"RFQ-{datetime.now().strftime('%Y%m')}-{random.randint(100, 999)}"
    
    cotation = DemandeCotation(
        company_id=current_user.company_id,
        prestataire_id=data.prestataire_id,
        demandeur_id=current_user.id,
        numero_dossier=numero_dossier,
        titre_besoin=data.titre_besoin,
        description_besoin=data.description_besoin,
        urgence=data.urgence or "NORMALE",
        date_intervention_souhaitee=data.date_intervention_souhaitee,
        lieu_intervention=data.lieu_intervention,
        budget_max_estime=data.budget_max_estime,
        statut="TRANSMIS"
    )
    db.add(cotation)
    db.commit()
    db.refresh(cotation)
    return _cotation_out(cotation)


@router.get("/cotations", response_model=List[CotationOut])
def get_mes_cotations(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_purchase_access)
):
    """Consulte l'historique des demandes de cotations émises par le département Achats"""
    query = db.query(DemandeCotation)
    if not current_user.is_superuser and current_user.company_id is not None:
        query = query.filter(DemandeCotation.company_id == current_user.company_id)
    cotations = query.order_by(DemandeCotation.created_at.desc()).limit(50).all()
    return [_cotation_out(c) for c in cotations]


# ============ DÉPANNAGE D'URGENCE : PRESTATAIRES RÉELS ============
@router.post("/depannage-urgent/recherche-proche")
def trouver_depanneur_plus_proche(payload: dict, db: Session = Depends(get_db), current_user: User = Depends(require_purchase_access)):
    """Liste les prestataires actifs joignables pour un dépannage d'urgence.

    Honnêteté : la table ``prestataires`` ne porte ni latitude/longitude ni
    coordonnées de zone - aucun classement par distance n'est donc possible.
    L'ancien code renvoyait 4 garages entièrement fabriqués (noms, adresses,
    forfaits inventés). On retourne désormais les prestataires réellement
    enregistrés avec leurs vrais contacts d'astreinte ; ``distance_km`` et
    ``eta_minutes`` restent à null car non mesurables.
    """
    lat_panne = payload.get("latitude")
    lng_panne = payload.get("longitude")
    type_panne = payload.get("type_panne", "PNEUMATIQUE")
    ville = (payload.get("ville") or "").strip()

    query = db.query(Prestataire).filter(Prestataire.est_actif.is_(True))
    if ville:
        query = query.filter(Prestataire.ville.ilike(f"%{ville}%"))
    prestataires = query.order_by(Prestataire.note_globale.desc()).limit(20).all()

    def _fiche(p: Prestataire) -> dict:
        return {
            "id": p.id,
            "nom": p.raison_sociale,
            "sigle": p.sigle,
            "ville": p.ville,
            "zone_portuaire": p.zone_portuaire,
            "adresse": p.adresse,
            "specialite": p.specialite,
            "tel": p.telephone_astreinte_24h or p.contact_telephone,
            "telephone_astreinte_24h": p.telephone_astreinte_24h,
            "contact_nom": p.contact_nom,
            "note_globale": p.note_globale,
            "taux_journalier_indicatif": float(p.taux_journalier_indicatif) if p.taux_journalier_indicatif is not None else None,
            "distance_km": None,   # non mesurable : pas de coordonnées en base
            "eta_minutes": None,   # idem
        }

    resultats = [_fiche(p) for p in prestataires]
    return {
        "coordonnees_panne": {"lat": lat_panne, "lng": lng_panne},
        "type_panne": type_panne,
        "depanneur_recommande": resultats[0] if resultats else None,
        "autres_depanneurs": resultats[1:],
        "statut": "PRESTATAIRES_LISTES" if resultats else "AUCUN_PRESTATAIRE",
        "note": "Tri par note globale : aucun prestataire ne porte de coordonnées GPS, la distance/ETA ne peut pas être calculée.",
    }


# ============ CONTRAT D'AFFRÈTEMENT : NON IMPLÉMENTÉ ============
@router.post("/affretement/contrat-signer")
def emettre_contrat_affretement(payload: dict, db: Session = Depends(get_db), current_user: User = Depends(require_purchase_access)):
    """Aucun mécanisme de signature électronique de contrat n'existe.

    L'ancienne version renvoyait un document affublé de
    ``statut_signature: SIGNE_NUMERIQUEMENT_CONJOINT`` et de valeurs par
    défaut (transporteur, trajet, prix) sans qu'aucune signature ait eu lieu -
    une affirmation contractuelle fausse. Refus honnête.
    """
    raise HTTPException(
        status_code=501,
        detail="La signature électronique de contrat d'affrètement n'est pas implémentée. Émettez le bon d'affrètement via le module achats, puis faites signer le document hors application."
    )


# ============ SÉQUESTRE ESCROW : NON IMPLÉMENTÉ ============
@router.post("/escrow/paiement-sequestre")
def bloquer_paiement_escrow(payload: dict, current_user: User = Depends(require_purchase_access)):
    """Aucun mécanisme de séquestre de fonds n'existe dans la plateforme.

    L'ancienne version répondait ``statut: FONDS_SOUS_SEQUESTRE`` sans qu'aucun
    fonds n'ait été bloqué - un faux statut financier. Refus honnête.
    """
    raise HTTPException(
        status_code=501,
        detail="Le séquestre de fonds (escrow) n'est pas implémenté. Utilisez le circuit de paiement standard (virement / mobile money) documenté dans le module finance."
    )

