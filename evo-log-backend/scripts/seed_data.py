"""
Database seeder — structure uniquement, aucune donnee metier de test.

Cree : plans d'abonnement SaaS, companies/organizations/agencies,
roles systeme, comptes plateforme/admin (level 0/1 uniquement) et
referentiels comptables OHADA (plan_comptable via migration 041,
journaux, exercice, comptes de base).

Les donnees metier (camions, stocks, factures, organigramme complet,
comptes RBAC par role) se creent via l'UI admin — jamais de seed.
"""
from sqlalchemy.orm import Session
from datetime import date
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
if hasattr(sys.stdout, 'reconfigure'):
    sys.stdout.reconfigure(encoding='utf-8')
if hasattr(sys.stderr, 'reconfigure'):
    sys.stderr.reconfigure(encoding='utf-8')

from app.core.database import engine, SessionLocal, Base
from app.core.security import get_password_hash
from app.models.tenant import Company, SubscriptionPlan, SubscriptionPlanType
from app.models.organization import Organization
from app.models.user import User, Role
from app.models.agency import Agency
from app.models.finance import Compte


def seed_subscription_plans(db: Session):
    """Create subscription plans for multi-tenant SAAS"""
    plans = [
        {
            "code": "ENTERPRISE",
            "nom": "SaaS Entreprise Portuaire & Multinationale",
            "type_plan": SubscriptionPlanType.ENTERPRISE,
            "description": "Accès intégral aux 82 modules : Opérations Navire, Acconage, SYDONIA+, Télémétrie FuelGuard, GMAO, B2B et BI Executive.",
            "prix_mensuel": 1500000.0,
            "prix_annuel": 15000000.0,
            "max_users": 100,
            "max_storage_mb": 51200,
            "max_apis_per_day": 50000,
            "modules_inclus": "all,super-admin,admin-tenant,admin-saas,transport,finance,magasin,parc,acconage,qhse,transit,maintenance,cotations,tracking,fuel-guard,procurement,compliance,bi,master-data,rh,client-portal"
        },
        {
            "code": "PRO",
            "nom": "SaaS Professionnel Flotte & Transit",
            "type_plan": SubscriptionPlanType.PRO,
            "description": "Idéal pour transporteurs et transitaires moyens (Gestion flotte, WMS, Comptabilité OHADA et Douane).",
            "prix_mensuel": 650000.0,
            "prix_annuel": 6500000.0,
            "max_users": 25,
            "max_storage_mb": 15360,
            "max_apis_per_day": 15000,
            "modules_inclus": "transport,finance,magasin,parc,transit,compliance,master-data,rh,dashboard"
        },
        {
            "code": "STARTER",
            "nom": "SaaS PME Starter Logistique",
            "type_plan": SubscriptionPlanType.STARTER,
            "description": "Pack de démarrage pour petites entreprises de transport routier et magasins locaux.",
            "prix_mensuel": 250000.0,
            "prix_annuel": 2500000.0,
            "max_users": 5,
            "max_storage_mb": 5120,
            "max_apis_per_day": 5000,
            "modules_inclus": "transport,magasin,finance,dashboard"
        }
    ]

    for p in plans:
        existing = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == p["code"]).first()
        if not existing:
            db.add(SubscriptionPlan(**p))
    db.commit()
    print("✓ Subscription plans seeded (Enterprise, Pro, Starter)")


def seed_companies(db: Session):
    """Seed multi-tenant companies"""
    plan_ent = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == "ENTERPRISE").first()
    plan_pro = db.query(SubscriptionPlan).filter(SubscriptionPlan.code == "PRO").first()

    companies = [
        {
            "code": "LPC",
            "nom": "Logistique Portuaire Cameroun SA",
            "legal_form": "Société Anonyme (SA)",
            "tax_id": "M051800023412P",
            "adresse": "Zone Portuaire Amont, Quai 14, Bonabéri",
            "ville": "Douala",
            "pays": "Cameroun",
            "telephone": "+237 233 42 15 80",
            "email": "contact@lpc-logistics.cm",
            "subscription_plan_id": plan_ent.id if plan_ent else None,
            "subscription_start": date(2026, 1, 1),
            "subscription_end": date(2027, 12, 31),
            "max_users": 100
        },
        {
            "code": "TCL",
            "nom": "Trans-Cameroon Logistics SARL",
            "legal_form": "SARL",
            "tax_id": "M082200045678B",
            "adresse": "Boulevard Maritime, Zone Industrielle Kribi",
            "ville": "Kribi",
            "pays": "Cameroun",
            "telephone": "+237 233 46 88 12",
            "email": "direction@tcl-cameroun.cm",
            "subscription_plan_id": plan_pro.id if plan_pro else None,
            "subscription_start": date(2026, 3, 1),
            "subscription_end": date(2027, 3, 1),
            "max_users": 25
        }
    ]

    for c in companies:
        existing = db.query(Company).filter(Company.code == c["code"]).first()
        if not existing:
            db.add(Company(**c))
    db.commit()
    print("✓ Companies seeded (LPC SA - Douala & TCL SARL - Kribi)")


def seed_organizations(db: Session):
    """Seed organizations for multi-tenant isolation"""
    orgs = [
        {"code": "LPC", "name": "Logistique Portuaire Cameroun SA", "slug": "lpc", "plan": "ENTERPRISE", "status": "ACTIVE"},
        {"code": "TCL", "name": "Trans-Cameroon Logistics SARL", "slug": "tcl", "plan": "BUSINESS", "status": "ACTIVE"},
    ]
    for o in orgs:
        existing = db.query(Organization).filter(Organization.code == o["code"]).first()
        if not existing:
            db.add(Organization(**o))
    db.commit()
    print("✓ Organizations seeded (LPC & TCL)")


def seed_agencies(db: Session):
    """Seed corporate operational agencies"""
    lpc_org = db.query(Organization).filter(Organization.code == "LPC").first()
    tcl_org = db.query(Organization).filter(Organization.code == "TCL").first()

    agencies = [
        Agency(code="HQ", name="Siège Douala Port", city="Douala", is_headquarters=True, organization_id=lpc_org.id if lpc_org else None),
        Agency(code="KRI", name="Agence Port Kribi", city="Kribi", is_headquarters=False, organization_id=lpc_org.id if lpc_org else None),
        Agency(code="BAO", name="Agence limbé Ouest", city="limbé", is_headquarters=False, organization_id=lpc_org.id if lpc_org else None),
        Agency(code="TCL-HQ", name="Siège TCL Kribi", city="Kribi", is_headquarters=True, organization_id=tcl_org.id if tcl_org else None),
        Agency(code="TCL-DLA", name="Bureau Liaison Douala", city="Douala", is_headquarters=False, organization_id=tcl_org.id if tcl_org else None),
    ]

    for agency in agencies:
        if not db.query(Agency).filter(Agency.code == agency.code).first():
            db.add(agency)
    db.commit()
    print("✓ Agencies seeded (Douala HQ, Kribi, limbé, Kribi TCL)")


def seed_roles(db: Session):
    """Seed comprehensive hierarchy of corporate roles"""
    roles_data = [
        {
            "name": "SUPER_ADMIN",
            "description": "Super Administrateur Plateforme SaaS CADC - Gestion des entreprises, abonnements et infrastructure",
            "level": 0,
            "is_system": True,
            "modules_allowed": "all,super-admin,admin-saas,admin-tenant,dashboard"
        },
        {
            "name": "ADMIN",
            "description": "Directeur Général / Administrateur de l'Entreprise - Gestion des utilisateurs, agences et paramètres locaux",
            "level": 1,
            "is_system": True,
            "modules_allowed": "all,admin,admin-tenant,dashboard,master-data,rh,settings,reports-bi"
        },
        {
            "name": "CHEF_MAGASIN",
            "description": "Chef du Département Magasin & Stocks - Supervision des entrepôts, réceptions et valorisations",
            "level": 2,
            "modules_allowed": "magasin,magasin-avance,magasin-douane,magasin-stock,reception-mag3,dashboard"
        },
        {
            "name": "MAGASINIER",
            "description": "Magasinier Opérateur - Préparations de commandes, inventaires et mouvements de stock",
            "level": 3,
            "modules_allowed": "magasin,magasin-stock,reception-mag3,dashboard"
        },
        {
            "name": "CHEF_COMPTABLE",
            "description": "Directeur Administratif & Financier / Chef Comptable - Clôtures OHADA, bilans et fiscalité Cameroun",
            "level": 2,
            "modules_allowed": "finance,finance-ohada,comptabilite-ohada,fiscalite-cameroun,auto-invoicing,dashboard,bi"
        },
        {
            "name": "FINANCIER",
            "description": "Comptable & Facturation - Écritures journalières, factures clients et règlements",
            "level": 3,
            "modules_allowed": "finance,auto-invoicing,paiement-local,transactions,dashboard"
        },
        {
            "name": "DIRECTEUR_TRANSPORT",
            "description": "Directeur des Opérations Transport - Stratégie de flotte, rentabilité et gestion des tournées",
            "level": 2,
            "modules_allowed": "transport,transport-avance,transport-flotte,transport-international,gps-tracking,parc,dashboard"
        },
        {
            "name": "DISPATCHER",
            "description": "Dispatcher Flotte & Régulateur - Affectation des camions, suivi temps réel et feuilles de route",
            "level": 3,
            "modules_allowed": "transport,transport-flotte,tracking,goods,dashboard"
        },
        {
            "name": "CHAUFFEUR",
            "description": "Chauffeur Routier - Bons de livraison, e-POD et application mobile",
            "level": 3,
            "modules_allowed": "chauffeur,mobile-chauffeur"
        },
        {
            "name": "DECLARANT_DOUANE",
            "description": "Déclarant en Douane & Transit - Procédures SYDONIA+, régimes suspensifs et Guichet Unique (GUCE)",
            "level": 2,
            "modules_allowed": "transit,transit-avance,transit-douane,real-customs,bill-of-loading,container-lifecycle,dashboard"
        },
        {
            "name": "CHEF_PARC",
            "description": "Chef de Parc & Maintenance GMAO - Maintenance préventive, engins, pièces de rechange et contrôle technique",
            "level": 2,
            "modules_allowed": "parc,parc-vehicules,maintenance,maintenance-gmao,fuel-guard,dashboard"
        },
        {
            "name": "RESPONSABLE_QHSE",
            "description": "Responsable QHSE - Qualité, Hygiène, Sécurité, Environnement et conformité portuaire ISPS",
            "level": 2,
            "modules_allowed": "qhse,qhse-securite,port-incidents,compliance,dashboard"
        },
        {
            "name": "AUDITEUR",
            "description": "Auditeur Interne & Contrôleur de Gestion - Traçabilité des opérations et conformité réglementaire",
            "level": 2,
            "modules_allowed": "audit,reporting,reports,reports-bi,bi,dashboard"
        },
 # Rôles Passifs & Support Administratif / Terrain
        {
            "name": "SECRETAIRE",
            "description": "Secrétariat de Direction & Accueil - Gestion administrative, courriers, notes et accueil",
            "level": 3,
            "modules_allowed": "portail-employe,chat,documents,dashboard"
        },
        {
            "name": "GARDIEN",
            "description": "Agent de Sécurité & Gardiennage - Contrôle d'accès portuaire, registre entrées/sorties et sécurité site",
            "level": 3,
            "modules_allowed": "portail-employe,chat,qhse,dashboard"
        },
        {
            "name": "AGENT_ENTRETIEN",
            "description": "Technicien de Surface & Hygiène - Entretien des locaux, propreté des entrepôts et des bureaux",
            "level": 3,
            "modules_allowed": "portail-employe,chat,dashboard"
        },
        {
            "name": "SUPPORT_IT",
            "description": "Technicien Support IT & Systèmes - Assistance aux postes utilisateurs, réseaux locaux et matériel",
            "level": 3,
            "modules_allowed": "portail-employe,chat,master-data,dashboard"
        },
        {
            "name": "CHEF_PERSONNEL",
            "description": "Chef du Personnel - Supervision N+1 des rôles passifs, plannings de garde 24/7, validation congés et dotations",
            "level": 2,
            "modules_allowed": "chef-personnel,rh,documents,chat,dashboard"
        },
        {
            "name": "ACHATS",
            "description": "Responsable Achats & Approvisionnements - Annuaire des sous-traitants, consultations et cotations logistiques",
            "level": 2,
            "modules_allowed": "annuaire-prestataires,purchase,suppliers,dashboard"
        }
    ]

    for role_data in roles_data:
        existing = db.query(Role).filter(Role.name == role_data["name"]).first()
        if not existing:
            db.add(Role(**role_data))
        else:
            for k, v in role_data.items():
                setattr(existing, k, v)
    db.commit()
    print("✓ 17 Specialized corporate roles seeded (including support & passive staff)")


def seed_users(db: Session):
    """Seed users for all roles across tenants with dedicated logins and passwords"""
    supadmin_pw = get_password_hash("supadmin123")
    default_pw = get_password_hash("admin123")

    lpc = db.query(Company).filter(Company.code == "LPC").first()
    tcl = db.query(Company).filter(Company.code == "TCL").first()
    lpc_org = db.query(Organization).filter(Organization.code == "LPC").first()
    tcl_org = db.query(Organization).filter(Organization.code == "TCL").first()
    agency_hq = db.query(Agency).filter(Agency.code == "HQ").first()
    agency_tcl = db.query(Agency).filter(Agency.code == "TCL-HQ").first()

    users_data = [
 # 1. Super Admin SaaS Platform
        {
            "username": "supadmin",
            "email": "superadmin@evo-log.cm",
            "full_name": "CADC Super Administrateur SaaS",
            "password": supadmin_pw,
            "is_superuser": True,
            "role_level": 0,
            "role": "SUPER_ADMIN",
            "company_id": None,
            "organization_id": None,
            "agency_id": None
        },
 # 2. Company 1 (LPC SA) - Corporate Organigramme
        {
            "username": "admin",
            "email": "admin@evo-log.cm",
            "full_name": "Directeur Général (LPC SA)",
            "password": default_pw,
            "is_superuser": False,
            "role_level": 1,
            "role": "ADMIN",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "chefmagasin",
            "email": "chef.magasin@evo-log.cm",
            "full_name": "Chef Département Magasin & Stocks",
            "password": default_pw,
            "role_level": 2,
            "role": "CHEF_MAGASIN",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "magasinier",
            "email": "magasinier@evo-log.cm",
            "full_name": "Jean Dupont (Magasinier)",
            "password": default_pw,
            "role_level": 3,
            "role": "MAGASINIER",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "chefcomptable",
            "email": "chef.comptable@evo-log.cm",
            "full_name": "Directeur Administratif & Financier OHADA",
            "password": default_pw,
            "role_level": 2,
            "role": "CHEF_COMPTABLE",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "financier",
            "email": "financier@evo-log.cm",
            "full_name": "Sophie Mensah (Comptable)",
            "password": default_pw,
            "role_level": 3,
            "role": "FINANCIER",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "dirtransport",
            "email": "directeur.transport@evo-log.cm",
            "full_name": "Directeur des Opérations Transport",
            "password": default_pw,
            "role_level": 2,
            "role": "DIRECTEUR_TRANSPORT",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "dispatcher",
            "email": "dispatcher@evo-log.cm",
            "full_name": "Marie Koulibaly (Dispatch Flotte)",
            "password": default_pw,
            "role_level": 3,
            "role": "DISPATCHER",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "chauffeur",
            "email": "chauffeur@evo-log.cm",
            "full_name": "Pierre Martin (Chauffeur Lourd)",
            "password": default_pw,
            "role_level": 3,
            "role": "CHAUFFEUR",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "douane",
            "email": "douane@evo-log.cm",
            "full_name": "Kofi Annan (Déclarant Douane Agréé)",
            "password": default_pw,
            "role_level": 2,
            "role": "DECLARANT_DOUANE",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "parc",
            "email": "parc@evo-log.cm",
            "full_name": "Amadou Diallo (Chef de Parc GMAO)",
            "password": default_pw,
            "role_level": 2,
            "role": "CHEF_PARC",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "qhse",
            "email": "qhse@evo-log.cm",
            "full_name": "Paul Nguessan (Responsable Sécurité QHSE)",
            "password": default_pw,
            "role_level": 2,
            "role": "RESPONSABLE_QHSE",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "auditor",
            "email": "auditor@evo-log.cm",
            "full_name": "Fatou Bensouda (Auditeur Interne)",
            "password": default_pw,
            "role_level": 2,
            "role": "AUDITEUR",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
 # 3. Personnel de Support & Rôles Passifs (LPC SA)
        {
            "username": "secretaire",
            "email": "secretaire@evo-log.cm",
            "full_name": "Amina Ngo Bell (Secrétaire de Direction)",
            "password": default_pw,
            "role_level": 3,
            "role": "SECRETAIRE",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "gardien",
            "email": "gardien@evo-log.cm",
            "full_name": "Moussa Bello (Agent de Sécurité & Gardiennage)",
            "password": default_pw,
            "role_level": 3,
            "role": "GARDIEN",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "entretien",
            "email": "entretien@evo-log.cm",
            "full_name": "Mama Jeanne Manga (Technicienne de Surface)",
            "password": default_pw,
            "role_level": 3,
            "role": "AGENT_ENTRETIEN",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "supportit",
            "email": "supportit@evo-log.cm",
            "full_name": "Alain Mbida (Technicien Support IT)",
            "password": default_pw,
            "role_level": 3,
            "role": "SUPPORT_IT",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "chefpersonnel",
            "email": "chef.personnel@evo-log.cm",
            "full_name": "Marcelle Mbarga (Chef du Personnel)",
            "password": default_pw,
            "role_level": 2,
            "role": "CHEF_PERSONNEL",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
        {
            "username": "respachats",
            "email": "achats@evo-log.cm",
            "full_name": "Alain Fouda (Responsable Achats & Sous-traitance)",
            "password": default_pw,
            "role_level": 2,
            "role": "ACHATS",
            "company_id": lpc.id if lpc else None,
            "organization_id": lpc_org.id if lpc_org else None,
            "agency_id": agency_hq.id if agency_hq else None
        },
 # 4. Company 2 (Trans-Cameroon Logistics SARL - Isolated Tenant)
        {
            "username": "admin_tcl",
            "email": "admin@tcl-cameroun.cm",
            "full_name": "Directeur Général (TCL SARL Kribi)",
            "password": default_pw,
            "role_level": 1,
            "role": "ADMIN",
            "company_id": tcl.id if tcl else None,
            "organization_id": tcl_org.id if tcl_org else None,
            "agency_id": agency_tcl.id if agency_tcl else None
        },
        {
            "username": "magasinier_tcl",
            "email": "magasin@tcl-cameroun.cm",
            "full_name": "Oumarou Sanda (Magasinier TCL)",
            "password": default_pw,
            "role_level": 3,
            "role": "MAGASINIER",
            "company_id": tcl.id if tcl else None,
            "organization_id": tcl_org.id if tcl_org else None,
            "agency_id": agency_tcl.id if agency_tcl else None
        }
    ]

    for user_data in users_data:
 # Structure uniquement : on ne seede que les comptes plateforme/admin
 # (level 0/1). Les comptes metier s'creent via l'UI admin ou les
 # migrations RBAC — jamais de donnees de test.
        if user_data.get("role_level", 3) > 1:
            continue
        role_name = user_data.pop("role")
        password = user_data.pop("password")
        
        user = db.query(User).filter(User.username == user_data["username"]).first()
        if not user:
            user = User(
                hashed_password=password,
                must_change_password=False,
                **user_data
            )
            db.add(user)
            db.flush()
        else:
            user.hashed_password = password
            for k, v in user_data.items():
                setattr(user, k, v)
            db.flush()
            
 # Assign role
        role = db.query(Role).filter(Role.name == role_name).first()
        if role and role not in user.roles:
            user.roles.append(role)

    db.commit()
    print("✓ Multi-tenant accounts seeded:")
    print("   👑 Super Admin SaaS: supadmin / supadmin123")
    print("   🏢 Company Admin LPC: admin / admin123")
    print("   🏢 Company Admin TCL: admin_tcl / admin123")
    print("   💼 12 Departmental accounts: chefmagasin, chefcomptable, dirtransport, etc.")


def seed_comptes_ohada(db: Session):
    """Create OHADA compliant chart of accounts"""
    comptes_data = [
        {"numero_compte": "101", "nom_compte": "Capital social", "type_compte": "passif"},
        {"numero_compte": "211", "nom_compte": "Terrains portuaires", "type_compte": "actif"},
        {"numero_compte": "241", "nom_compte": "Matériel automobile et camions", "type_compte": "actif"},
        {"numero_compte": "244", "nom_compte": "Matériel et outillage d'acconage", "type_compte": "actif"},
        {"numero_compte": "311", "nom_compte": "Marchandises générales en magasin", "type_compte": "actif"},
        {"numero_compte": "411", "nom_compte": "Clients logistiques & transitaires", "type_compte": "actif"},
        {"numero_compte": "401", "nom_compte": "Fournisseurs de services & carburant", "type_compte": "passif"},
        {"numero_compte": "442", "nom_compte": "État, retenues à la source (IRPP/TVA)", "type_compte": "passif"},
        {"numero_compte": "521", "nom_compte": "Banque BICEC / Société Générale", "type_compte": "actif"},
        {"numero_compte": "571", "nom_compte": "Caisse principale Douala", "type_compte": "actif"},
        {"numero_compte": "601", "nom_compte": "Achats de consommables et carburant", "type_compte": "charge"},
        {"numero_compte": "612", "nom_compte": "Redevances portuaires PAD / PAK", "type_compte": "charge"},
        {"numero_compte": "624", "nom_compte": "Transports de biens & sous-traitance", "type_compte": "charge"},
        {"numero_compte": "661", "nom_compte": "Rémunérations directes du personnel", "type_compte": "charge"},
        {"numero_compte": "701", "nom_compte": "Prestations de transport routier", "type_compte": "produit"},
        {"numero_compte": "706", "nom_compte": "Services d'acconage et manutention", "type_compte": "produit"},
        {"numero_compte": "708", "nom_compte": "Commissions de transit et dédouanement", "type_compte": "produit"},
    ]

    for compte_data in comptes_data:
        if not db.query(Compte).filter(Compte.numero_compte == compte_data["numero_compte"]).first():
            db.add(Compte(**compte_data))
    db.commit()
    print("✓ OHADA accounts seeded (Classes 1 to 7)")



def main():
    print("🌱 Starting EVO-LOG SAAS Database Seeding...")
    import app.main  # noqa: F401 — enregistre TOUS les modeles (create_all complet)
    Base.metadata.create_all(bind=engine)
    print("✓ Database tables verified")

    db = SessionLocal()
    try:
        seed_subscription_plans(db)
        seed_companies(db)
        seed_organizations(db)
        seed_agencies(db)
        seed_roles(db)
        seed_users(db)
        seed_comptes_ohada(db)

        print("\n" + "=" * 60)
        print("✅ DATABASE SEEDING COMPLETED SUCCESSFULLY!")
        print("=" * 60)
        print("🔐 CREDENTIALS SUMMARY:")
        print("   👑 SUPER ADMIN (Plateforme SaaS CADC):")
        print("      Username : supadmin")
        print("      Password : supadmin123")
        print("\n   🏢 COMPANY ADMIN (LPC SA - Douala):")
        print("      Username : admin (ou admin@evo-log.cm)")
        print("      Password : admin123")
        print("\n   🏢 COMPANY ADMIN (TCL SARL - Kribi - Tenant 2):")
        print("      Username : admin_tcl")
        print("      Password : admin123")
        print("\n   👥 Comptes metier : aucun seed — creation via l'UI admin")
        print("=" * 60)

    except Exception as e:
        print(f"❌ Error during seeding: {e}")
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()