"""
Router Chef du Personnel - Supervision N+1 des Rôles Passifs
(Secrétaires, Gardiens, Agents d'Entretien, Support IT)
Contrôle d'accès strict : CHEF_PERSONNEL, RH, ADMIN, SUPER_ADMIN
"""
import re
from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session
from sqlalchemy import or_, and_, desc, func
from typing import List, Optional
from pydantic import BaseModel
from datetime import datetime, date

from app.core.database import get_db
from app.core.tenant_access import scope_query
from app.core.security import get_current_user
from app.models.user import User, Role
from app.models.agency import Agency
from app.models.chef_personnel import PlanningGarde, PointageVacation, DotationEPI
from app.models.rh import Conge, TypeConge, StatutConge, EvaluationPerformance

router = APIRouter()

AUTHORIZED_ROLES = {"CHEF_PERSONNEL", "RH", "ADMIN", "SUPER_ADMIN"}
SUPERVISED_ROLES = {"SECRETAIRE", "GARDIEN", "AGENT_ENTRETIEN", "SUPPORT_IT"}


def resolve_current_user(
    identity = Depends(get_current_user),
    db: Session = Depends(get_db)
) -> User:
 # get_current_user renvoie deja un User ORM valide et actif: le passer
 # tel quel. Sans ce cas, str(User) ne matchait ni username ni email et
 # tout le module repondait 401 meme avec un jeton legitime. La chaine
 # (id numerique ou email/username) reste acceptee pour la compat legacy.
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


def require_chef_personnel_access(current_user: User = Depends(resolve_current_user)) -> User:
    """Vérifie l'habilitation du Chef du Personnel, RH ou Direction"""
    if current_user.is_superuser:
        return current_user
    
    user_roles = [r.name.upper() for r in current_user.roles] if hasattr(current_user, "roles") and current_user.roles else []
    if not any(r in AUTHORIZED_ROLES for r in user_roles):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Accès Réservé : Seul le Chef du Personnel, la DRH ou la Direction Générale peuvent accéder à ce module."
        )
    return current_user


# ==========================================
# SCHEMAS PYDANTIC
# ==========================================

class EffectifOut(BaseModel):
    id: int
    username: str
    full_name: str
    email: str
    telephone: Optional[str] = None
    role: str
 # Agence, quart et presence peuvent rester vides: un agent sans rattachement
 # materialise une information manquante, alors qu'une valeur par defaut ("Siège
 # Douala", "Standard (08h-17h)") serait une donnee inventee, reprise telle
 # quelle par l'ecran et par toute decision prise dessus.
    agency_name: Optional[str] = None
    statut_presence: Optional[str] = None  # EN_POSTE, EN_REPOS, EN_CONGE
    quart_actuel: Optional[str] = None
    dernier_pointage: Optional[str] = None

    class Config:
        from_attributes = True


class CongeOut(BaseModel):
    id: int
    employe_id: int
    employe_nom: str
    employe_role: str
    type_conge: str
    date_debut: date
    date_fin: date
    jours_ouvrables: int
    motif: Optional[str] = None
 # Valeurs d'enum reelles: en_attente, approuve, refuse, en_cours, termine,
 # annule. La colonne de base est un horodatage, pas une date simple.
    statut: str
    date_demande: Optional[datetime] = None
    commentaire_superviseur: Optional[str] = None
    motif_refus: Optional[str] = None

    class Config:
        from_attributes = True


class DecisionCongeIn(BaseModel):
    decision: str # APPROUVER ou REJETER
    commentaire: Optional[str] = ""


class PlanningGardeOut(BaseModel):
    id: int
    employe_id: int
    employe_nom: str
    employe_role: str
    date_jour: date
    quart: str # JOUR, NUIT, MATIN, SOIR, STANDARD
    poste_assigne: str
    statut: str # PLANIFIE, CONFIRME, EN_POSTE, TERMINE, ABSENT, REMPLACE
    observations: Optional[str] = None

    class Config:
        from_attributes = True


class PlanningGardeCreate(BaseModel):
    employe_id: int
    date_jour: date
    quart: str
    poste_assigne: str
    observations: Optional[str] = None


class PointageOut(BaseModel):
    id: int
    employe_id: int
    employe_nom: str
    employe_role: str
    date_pointage: date
    heure_arrivee: str
    heure_depart: Optional[str] = None
    heures_effectives: float
    droit_panier_nuit: bool
    montant_panier: float
    est_valide: bool
    remarques: Optional[str] = None

    class Config:
        from_attributes = True


class PointageCreate(BaseModel):
    employe_id: int
    date_pointage: date
    heure_arrivee: str
    heure_depart: Optional[str] = None
    heures_effectives: Optional[float] = 8.0
    droit_panier_nuit: Optional[bool] = False
    montant_panier: Optional[float] = 0.0
    remarques: Optional[str] = None


class DotationOut(BaseModel):
    id: int
    employe_id: int
    employe_nom: str
    employe_role: str
    designation: str
    categorie: str
    date_remise: date
    date_renouvellement_prevue: Optional[date] = None
    numero_serie: Optional[str] = None
    etat: str
    est_restitue: bool
    observations: Optional[str] = None

    class Config:
        from_attributes = True


class DotationCreate(BaseModel):
    employe_id: int
    designation: str
    categorie: Optional[str] = "EPI"
    date_remise: date
    date_renouvellement_prevue: Optional[date] = None
    numero_serie: Optional[str] = None
    etat: Optional[str] = "NEUF"
    observations: Optional[str] = None


# ==========================================
# ENDPOINTS
# ==========================================

@router.get("/effectifs", response_model=List[EffectifOut])
def get_effectifs_supervises(
    role: Optional[str] = None,
    statut: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_chef_personnel_access)
):
    """Liste tous les agents sous supervision N+1 (Secrétaires, Gardiens, Entretien, IT)"""
    users_query = scope_query(
        db.query(User).filter(User.is_active == True),
        User,
        current_user,)

    users = users_query.all()
    results = []
    today = date.today()
    ids = [u.id for u in users]

 # Trois lectures groupees plutot que trois queries par agent: planning du
 # jour, conge approuve couvrant le jour, dernier emargement.
    plannings = {}
    if ids:
        for p in db.query(PlanningGarde).filter(
            PlanningGarde.employe_id.in_(ids), PlanningGarde.date_jour == today
        ).all():
            plannings[p.employe_id] = p

    en_conge = set()
    if ids:
        en_conge = {
            r[0] for r in db.query(Conge.employe_id).filter(
                Conge.employe_id.in_(ids),
                Conge.date_debut <= today,
                Conge.date_fin >= today,
                Conge.statut.in_([StatutConge.APPROUVE, StatutConge.EN_COURS]),).distinct().all()
        }

    derniers_pointages = {}
    if ids:
        bornes = db.query(
            PointageVacation.employe_id,
            func.max(PointageVacation.date_pointage).label("date_pointage"),).filter(PointageVacation.employe_id.in_(ids)).group_by(
            PointageVacation.employe_id
        ).all()
        bornes_par_id = {e: d for e, d in bornes}
        if bornes_par_id:
            for p in db.query(PointageVacation).filter(
                PointageVacation.employe_id.in_(list(bornes_par_id))
            ).all():
                if p.date_pointage == bornes_par_id.get(p.employe_id):
                    derniers_pointages.setdefault(p.employe_id, p)

    for u in users:
        u_roles = [r.name.upper() for r in u.roles] if u.roles else []
 # Filtrer uniquement les rôles passifs ou le rôle spécifié
        active_role = next((r for r in u_roles if r in SUPERVISED_ROLES), None)
        if not active_role:
            continue
        if role and active_role != role:
            continue

        agency_name = (getattr(u.agency, 'name', None) or getattr(u.agency, 'nom', None)) if u.agency else None

        planning = plannings.get(u.id)
        pointage = derniers_pointages.get(u.id)

 # Presence: EN_CONGE et EN_POSTE viennent de donnees ecrites. Sans
 # planning du jour, aucun element ne permet d'affirmer que l'agent est
 # "en repos": la cellule reste vide.
        if u.id in en_conge:
            presence = "EN_CONGE"
        elif planning is None:
            presence = None
        elif planning.statut in ["CONFIRME", "EN_POSTE"]:
            presence = "EN_POSTE"
        else:
            presence = "EN_REPOS"
        quart_text = planning.quart if planning else None
        dernier_p = f"{pointage.date_pointage} {pointage.heure_arrivee}" if pointage else "Aucun émargement"

        if statut and presence != statut:
            continue

        results.append(EffectifOut(
            id=u.id,
            username=u.username,
            full_name=u.full_name or u.username,
            email=u.email,
 # Le numero de telephone est celui du compte, rien d'autre: un
 # "+237 699 00 12 34" de secours etait compose par l'annuaire pour
 # tout agent sans telephone saisi, et l'appel partait dans le vide.
            telephone=u.phone,
            role=active_role,
            agency_name=agency_name,
            statut_presence=presence,
            quart_actuel=quart_text,
            dernier_pointage=dernier_p
        ))

    return results


@router.get("/conges", response_model=List[CongeOut])
def get_demandes_conges(
    statut: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_chef_personnel_access)
):
    """Consulte les demandes de congés nécessitant validation N+1"""
    query = db.query(Conge)
    if statut:
 # Le filtre passe par l'enum: une valeur inconnue ne doit pas partir en
 # requete (elle leverait LookupError au bind, donc en 500).
        try:
            query = query.filter(Conge.statut == StatutConge(statut.lower()))
        except ValueError:
            raise HTTPException(
                status_code=400,
                detail="statut de conge inconnu : "
                       + ", ".join(s.value for s in StatutConge))

    conges = query.order_by(Conge.created_at.desc()).limit(50).all()
    results = []

    for c in conges:
        emp = db.query(User).filter(User.id == c.employe_id).first()
        emp_name = emp.full_name if emp else f"Agent #{c.employe_id}"
        emp_role = emp.roles[0].name if emp and emp.roles else "EMPLOYE"
        t_conge = c.type_conge.value if hasattr(c.type_conge, 'value') else str(c.type_conge)
        st_conge = c.statut.value if hasattr(c.statut, 'value') else str(c.statut)

        results.append(CongeOut(
            id=c.id,
            employe_id=c.employe_id,
            employe_nom=emp_name,
            employe_role=emp_role,
 # Valeurs d'enum brutes ("conge_annuel", "en_attente"): l'ecran
 # traduit, en francais comme en anglais. Le nombre de jours est celui
 # demande et enregistre, pas un calcul de jours calendaires.
            type_conge=t_conge,
            date_debut=c.date_debut,
            date_fin=c.date_fin,
            jours_ouvrables=c.nombre_jours,
            motif=c.motif,
            statut=st_conge,
            date_demande=c.date_demande,
            commentaire_superviseur=c.commentaire_approbation,
            motif_refus=c.motif_refus,))

    return results


@router.post("/conges/{conge_id}/decision", response_model=CongeOut)
def decider_conge(
    conge_id: int,
    data: DecisionCongeIn,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_chef_personnel_access)
):
    """Validation ou Rejet direct par le N+1 Chef du Personnel"""
    conge = db.query(Conge).filter(Conge.id == conge_id).first()
    if not conge:
        raise HTTPException(status_code=404, detail="Demande de congé introuvable")

    approuve = data.decision.upper() in ["APPROUVER", "VALIDE", "APPROUVE"]
    if not approuve and data.decision.upper() not in ["REJETER", "REFUSER", "REFUSE"]:
        raise HTTPException(
            status_code=400,
            detail="decision attendue : APPROUVER ou REJETER")
    if conge.statut not in (StatutConge.EN_ATTENTE, None):
 # Une decision deja prise ne se recrit pas en passant: l'historique de
 # la demande doit rester lisible pour le salarie concerne.
        st = conge.statut.value if hasattr(conge.statut, 'value') else str(conge.statut)
        raise HTTPException(
            status_code=409,
            detail=f"Cette demande a deja ete tranchee (statut : {st}).")

    conge.statut = StatutConge.APPROUVE if approuve else StatutConge.REFUSE
    conge.approbateur_id = current_user.id
 # Un rejet sans motif saisi reste SANS motif: l'ecran le dit. L'application
 # n'invente pas une raison que le decideur n'a pas donnee.
    conge.motif_refus = None if approuve else ((data.commentaire or "").strip() or None)
    conge.commentaire_approbation = data.commentaire or (
        f"Décision enregistrée par {current_user.full_name or current_user.username} (Chef du Personnel)")
    conge.date_approbation = datetime.now()

    db.commit()
    db.refresh(conge)

    emp = db.query(User).filter(User.id == conge.employe_id).first()
    emp_name = emp.full_name if emp else f"Agent #{conge.employe_id}"
    emp_role = emp.roles[0].name if emp and emp.roles else "EMPLOYE"
    t_conge = conge.type_conge.value if hasattr(conge.type_conge, 'value') else str(conge.type_conge)
    st_conge = conge.statut.value if hasattr(conge.statut, 'value') else str(conge.statut)

    return CongeOut(
        id=conge.id,
        employe_id=conge.employe_id,
        employe_nom=emp_name,
        employe_role=emp_role,
        type_conge=t_conge,
        date_debut=conge.date_debut,
        date_fin=conge.date_fin,
        jours_ouvrables=conge.nombre_jours,
        motif=conge.motif,
        statut=st_conge,
        date_demande=conge.date_demande,
        commentaire_superviseur=conge.commentaire_approbation,
        motif_refus=conge.motif_refus,)


@router.get("/plannings", response_model=List[PlanningGardeOut])
def get_plannings_gardes(
    date_jour: Optional[date] = None,
    quart: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_chef_personnel_access)
):
    """Grille des tours de garde et vacations 24/7"""
    query = db.query(PlanningGarde)
    if not current_user.is_superuser and current_user.company_id:
        query = query.filter(PlanningGarde.company_id == current_user.company_id)
    if date_jour:
        query = query.filter(PlanningGarde.date_jour == date_jour)
    if quart:
        query = query.filter(PlanningGarde.quart == quart)

    plannings = query.order_by(PlanningGarde.date_jour.desc()).limit(100).all()
    results = []

    for p in plannings:
        emp = db.query(User).filter(User.id == p.employe_id).first()
        emp_name = emp.full_name if emp else f"Agent #{p.employe_id}"
        emp_role = emp.roles[0].name if emp and emp.roles else "AGENT"

        results.append(PlanningGardeOut(
            id=p.id,
            employe_id=p.employe_id,
            employe_nom=emp_name,
            employe_role=emp_role,
            date_jour=p.date_jour,
            quart=p.quart,
            poste_assigne=p.poste_assigne,
            statut=p.statut,
            observations=p.observations
        ))

    return results


@router.post("/plannings", response_model=PlanningGardeOut, status_code=status.HTTP_201_CREATED)
def planifier_garde(
    data: PlanningGardeCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_chef_personnel_access)
):
    """Planifie un tour de garde ou une affectation de quart"""
    planning = PlanningGarde(
        company_id=current_user.company_id,
        employe_id=data.employe_id,
        superviseur_id=current_user.id,
        date_jour=data.date_jour,
        quart=data.quart,
        poste_assigne=data.poste_assigne,
        statut="PLANIFIE",
        observations=data.observations
    )
    db.add(planning)
    db.commit()
    db.refresh(planning)

    emp = db.query(User).filter(User.id == planning.employe_id).first()
    emp_name = emp.full_name if emp else f"Agent #{planning.employe_id}"
    emp_role = emp.roles[0].name if emp and emp.roles else "AGENT"

    return PlanningGardeOut(
        id=planning.id,
        employe_id=planning.employe_id,
        employe_nom=emp_name,
        employe_role=emp_role,
        date_jour=planning.date_jour,
        quart=planning.quart,
        poste_assigne=planning.poste_assigne,
        statut=planning.statut,
        observations=planning.observations
    )


@router.get("/pointages", response_model=List[PointageOut])
def get_pointages(
    date_pointage: Optional[date] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_chef_personnel_access)
):
    """Registre des émargements, heures effectives et paniers de nuit"""
    query = db.query(PointageVacation)
    if not current_user.is_superuser and current_user.company_id:
        query = query.filter(PointageVacation.company_id == current_user.company_id)
    if date_pointage:
        query = query.filter(PointageVacation.date_pointage == date_pointage)

    pointages = query.order_by(PointageVacation.date_pointage.desc()).limit(100).all()
    results = []

    for pt in pointages:
        emp = db.query(User).filter(User.id == pt.employe_id).first()
        emp_name = emp.full_name if emp else f"Agent #{pt.employe_id}"
        emp_role = emp.roles[0].name if emp and emp.roles else "AGENT"

        results.append(PointageOut(
            id=pt.id,
            employe_id=pt.employe_id,
            employe_nom=emp_name,
            employe_role=emp_role,
            date_pointage=pt.date_pointage,
            heure_arrivee=pt.heure_arrivee,
            heure_depart=pt.heure_depart,
            heures_effectives=float(pt.heures_effectives or 8.0),
            droit_panier_nuit=bool(pt.droit_panier_nuit),
            montant_panier=float(pt.montant_panier or 0.0),
            est_valide=bool(pt.est_valide),
            remarques=pt.remarques
        ))

    return results


@router.post("/pointages", response_model=PointageOut, status_code=status.HTTP_201_CREATED)
def enregistrer_pointage(
    data: PointageCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_chef_personnel_access)
):
    """Enregistre ou certifie un pointage par le Chef du Personnel"""
    pointage = PointageVacation(
        company_id=current_user.company_id,
        employe_id=data.employe_id,
        valide_par_id=current_user.id,
        date_pointage=data.date_pointage,
        heure_arrivee=data.heure_arrivee,
        heure_depart=data.heure_depart,
        heures_effectives=data.heures_effectives or 8.0,
        droit_panier_nuit=data.droit_panier_nuit or False,
        montant_panier=data.montant_panier or (3500.0 if data.droit_panier_nuit else 0.0),
        est_valide=True,
        remarques=data.remarques
    )
    db.add(pointage)
    db.commit()
    db.refresh(pointage)

    emp = db.query(User).filter(User.id == pointage.employe_id).first()
    emp_name = emp.full_name if emp else f"Agent #{pointage.employe_id}"
    emp_role = emp.roles[0].name if emp and emp.roles else "AGENT"

    return PointageOut(
        id=pointage.id,
        employe_id=pointage.employe_id,
        employe_nom=emp_name,
        employe_role=emp_role,
        date_pointage=pointage.date_pointage,
        heure_arrivee=pointage.heure_arrivee,
        heure_depart=pointage.heure_depart,
        heures_effectives=float(pointage.heures_effectives),
        droit_panier_nuit=pointage.droit_panier_nuit,
        montant_panier=float(pointage.montant_panier),
        est_valide=pointage.est_valide,
        remarques=pointage.remarques
    )


@router.get("/dotations", response_model=List[DotationOut])
def get_dotations_epi(
    categorie: Optional[str] = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_chef_personnel_access)
):
    """Registre des équipements de travail, dotations de sécurité ISPS et matériel"""
    query = db.query(DotationEPI)
    if not current_user.is_superuser and current_user.company_id:
        query = query.filter(DotationEPI.company_id == current_user.company_id)
    if categorie:
        query = query.filter(DotationEPI.categorie == categorie)

    dotations = query.order_by(DotationEPI.date_remise.desc()).limit(100).all()
    results = []

    for d in dotations:
        emp = db.query(User).filter(User.id == d.employe_id).first()
        emp_name = emp.full_name if emp else f"Agent #{d.employe_id}"
        emp_role = emp.roles[0].name if emp and emp.roles else "AGENT"

        results.append(DotationOut(
            id=d.id,
            employe_id=d.employe_id,
            employe_nom=emp_name,
            employe_role=emp_role,
            designation=d.designation,
            categorie=d.categorie,
            date_remise=d.date_remise,
            date_renouvellement_prevue=d.date_renouvellement_prevue,
            numero_serie=d.numero_serie,
            etat=d.etat,
            est_restitue=d.est_restitue,
            observations=d.observations
        ))

    return results


@router.post("/dotations", response_model=DotationOut, status_code=status.HTTP_201_CREATED)
def attribuer_dotation(
    data: DotationCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_chef_personnel_access)
):
    """Attribue un équipement de protection ou de travail à un agent"""
    dotation = DotationEPI(
        company_id=current_user.company_id,
        employe_id=data.employe_id,
        attribue_par_id=current_user.id,
        designation=data.designation,
        categorie=data.categorie or "EPI",
        date_remise=data.date_remise,
        date_renouvellement_prevue=data.date_renouvellement_prevue,
        numero_serie=data.numero_serie,
        etat=data.etat or "NEUF",
        est_restitue=False,
        observations=data.observations
    )
    db.add(dotation)
    db.commit()
    db.refresh(dotation)

    emp = db.query(User).filter(User.id == dotation.employe_id).first()
    emp_name = emp.full_name if emp else f"Agent #{dotation.employe_id}"
    emp_role = emp.roles[0].name if emp and emp.roles else "AGENT"

    return DotationOut(
        id=dotation.id,
        employe_id=dotation.employe_id,
        employe_nom=emp_name,
        employe_role=emp_role,
        designation=dotation.designation,
        categorie=dotation.categorie,
        date_remise=dotation.date_remise,
        date_renouvellement_prevue=dotation.date_renouvellement_prevue,
        numero_serie=dotation.numero_serie,
        etat=dotation.etat,
        est_restitue=dotation.est_restitue,
        observations=dotation.observations
    )


# ============ PASSERELLE POINTEUSE BIOMETRIQUE / RFID QUAI ============
@router.post("/pointage-biometrique", status_code=status.HTTP_201_CREATED)
def enregistrer_pointage_biometrique(payload: dict, db: Session = Depends(get_db), current_user: User = Depends(require_chef_personnel_access)):
    """Enregistre une vacation pointée (badge/RFID) dans ``pointages_vacation``.

    L'ancienne version ne persistait RIEN et renvoyait des valeurs par défaut
    fabriquées (badge ``BADGE-PAD-042``, terminal ``POINTEUSE-GUERITE-QUAI-14``,
    8 h effectives) présentées comme synchronisées paie - une fausse donnée.
    Désormais : l'employé, la date et l'arrivée sont exigés ; les heures sont
    calculées depuis les horaires réels ou fournies explicitement ; le badge et
    le terminal sont conservés dans ``remarques`` à titre d'audit ; le pointage
    reste ``est_valide=False`` jusqu'à validation par le Chef du Personnel.
    """
    employe_id = payload.get("employe_id")
    try:
        employe_id = int(employe_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="employe_id requis (entier).")
    employe = db.query(User).filter(User.id == employe_id).first()
    if not employe:
        raise HTTPException(status_code=404, detail=f"Employé {employe_id} introuvable.")

    date_pointage = payload.get("date_pointage") or datetime.now().date().isoformat()
    try:
        date_pointage = date.fromisoformat(str(date_pointage)[:10])
    except ValueError:
        raise HTTPException(status_code=400, detail="date_pointage doit être au format AAAA-MM-JJ.")

    heure_arrivee = (payload.get("heure_arrivee") or "").strip()
    if not re.match(r"^\d{1,2}:\d{2}$", heure_arrivee):
        raise HTTPException(status_code=400, detail="heure_arrivee requise au format HH:MM.")
    heure_depart = (payload.get("heure_depart") or "").strip() or None
    if heure_depart and not re.match(r"^\d{1,2}:\d{2}$", heure_depart):
        raise HTTPException(status_code=400, detail="heure_depart invalide : format HH:MM attendu.")

    heures_travaillees = None
    if heure_arrivee and heure_depart:
        try:
            h0, m0 = map(int, heure_arrivee.split(":"))
            h1, m1 = map(int, heure_depart.split(":"))
            heures_travaillees = round(((h1 * 60 + m1) - (h0 * 60 + m0)) / 60.0, 2)
            if heures_travaillees < 0:
                heures_travaillees += 24.0  # vacation de nuit
        except (ValueError, TypeError):
            heures_travaillees = None
    if heures_travaillees is None:
        try:
            heures_travaillees = float(payload.get("heures_effectives"))
        except (TypeError, ValueError):
            raise HTTPException(
                status_code=400,
                detail="Fournir heure_depart ou heures_effectives : les heures travaillées ne peuvent pas être devinées.")
        if heures_travaillees <= 0:
            raise HTTPException(status_code=400, detail="heures_effectives doit être > 0.")

    badge_id = (payload.get("badge_rfid") or "").strip() or None
    terminal_id = (payload.get("terminal_id") or "").strip() or None
    est_nuit = bool(payload.get("travail_nuit", False))
    est_dimanche = bool(payload.get("dimanche_ou_ferie", False))
    droit_panier_nuit = bool(payload.get("droit_panier_nuit", est_nuit))

 # Calculs indicatifs selon Convention Collective Transports Cameroun -
 # valeurs de majoration légales, pas des données persistées.
    heures_normales = min(heures_travaillees, 8.0)
    heures_suppl = max(0.0, heures_travaillees - 8.0)
    taux_majoration_nuit = 0.50 if est_nuit else 0.0
    taux_majoration_ferie = 1.00 if est_dimanche else (0.20 if heures_suppl > 0 else 0.0)

    remarques = "; ".join(filter(None, [
        f"Pointage {payload.get('type_event', 'ENTREE')}",
        f"badge={badge_id}" if badge_id else None,
        f"terminal={terminal_id}" if terminal_id else None,
        "En attente de validation RH",
    ]))[:200]

    pointage = PointageVacation(
        company_id=current_user.company_id,
        employe_id=employe_id,
        valide_par_id=None,
        date_pointage=date_pointage,
        heure_arrivee=heure_arrivee,
        heure_depart=heure_depart,
        heures_effectives=heures_travaillees,
        droit_panier_nuit=droit_panier_nuit,
        montant_panier=0,
        est_valide=False,
        remarques=remarques,
    )
    db.add(pointage)
    db.commit()
    db.refresh(pointage)

    return {
        "id": pointage.id,
        "employe_id": employe_id,
        "employe_nom": employe.full_name or employe.username,
        "date_pointage": pointage.date_pointage.isoformat(),
        "heure_arrivee": heure_arrivee,
        "heure_depart": heure_depart,
        "heures_travaillees": heures_travaillees,
        "badge_rfid": badge_id,
        "terminal_pointage": terminal_id,
        "type_evenement": payload.get("type_event", "ENTREE"),
        "horodatage": datetime.now().isoformat(),
        "heures_normales": heures_normales,
        "heures_supplementaires": heures_suppl,
        "majoration_nuit_pct": int(taux_majoration_nuit * 100),
        "majoration_dimanche_ferie_pct": int(taux_majoration_ferie * 100),
        "est_valide": False,
        "statut": "ENREGISTRE_A_VALIDER",
    }


# ============ ENTRETIENS ANNUELS & EVALUATION DES COMPETENCES GPEC ============
@router.post("/evaluations/entretien-annuel", status_code=status.HTTP_201_CREATED)
def enregistrer_entretien_annuel(payload: dict, db: Session = Depends(get_db), current_user: User = Depends(require_chef_personnel_access)):
    """Enregistre un entretien annuel dans ``evaluations_performance``.

    L'ancienne version renvoyait une évaluation entièrement fabriquée : note
    4.5/5 par défaut, habilitations CACES/IMDG/SST inventées, appréciation
    direction rédigée par le code. Désormais tout ce qui est persisté provient
    de la saisie ; les habilitations déclarées sont renvoyées comme données
    *déclarées* (aucune table ne les certifie) et ne sont jamais complétées
    par des valeurs par défaut.
    """
    employe_id = payload.get("employe_id")
    try:
        employe_id = int(employe_id)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="employe_id requis (entier).")
    employe = db.query(User).filter(User.id == employe_id).first()
    if not employe:
        raise HTTPException(status_code=404, detail=f"Employé {employe_id} introuvable.")

    note = payload.get("note_globale")
    try:
        note = float(note)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="note_globale requise (nombre, ex. 4.5 sur 5).")
    if not (0 <= note <= 5):
        raise HTTPException(status_code=400, detail="note_globale doit être comprise entre 0 et 5.")

    try:
        objectifs_atteints = int(payload.get("objectifs_atteints") or 0)
        objectifs_total = int(payload.get("objectifs_total") or 0)
    except (TypeError, ValueError):
        raise HTTPException(status_code=400, detail="objectifs_atteints/objectifs_total doivent être entiers.")
    if objectifs_atteints < 0 or objectifs_total < 0 or objectifs_atteints > objectifs_total:
        raise HTTPException(status_code=400, detail="Compteurs d'objectifs incohérents.")

    annee = int(payload.get("annee") or datetime.now().year)
    evaluation = EvaluationPerformance(
        company_id=current_user.company_id,
        employe_id=employe_id,
        evaluateur_id=current_user.id,
        periode_debut=date(annee, 1, 1),
        periode_fin=date(annee, 12, 31),
        note_globale=note,
        objectifs_atteints=objectifs_atteints,
        objectifs_total=objectifs_total,
        commentaires=(payload.get("commentaires") or payload.get("appreciation_direction") or "")[:4000] or None,
    )
    db.add(evaluation)
    db.commit()
    db.refresh(evaluation)

    return {
        "id": evaluation.id,
        "evaluation_id": f"EVAL-{annee}-{employe_id:04d}",
        "employe_id": employe_id,
        "employe_nom": employe.full_name or employe.username,
        "annee": annee,
        "note_performance": note,
        "objectifs_atteints": objectifs_atteints,
        "objectifs_total": objectifs_total,
        "commentaires": evaluation.commentaires,
        "date_evaluation": evaluation.date_evaluation.isoformat() if evaluation.date_evaluation else None,
        "habilitations_declarees": payload.get("habilitations_valides") or [],
        "formations_souhaitees": payload.get("formations_souhaitees") or [],
        "note_habilitations": "Habilitations déclarées par le déclarant : aucune certification n'est vérifiée par la plateforme.",
    }
