"""Catalogue central des permissions granulaires EVO-LOG.

Source de verite unique utilisee par :
  - la migration de seed (creation des lignes ``permissions`` + roles metier) ;
  - l'endpoint ``GET /api/v1/permissions/catalog`` (arborescence UI) ;
  - la configuration des roles dans l'admin frontend.

Format d'un code : ``module.sous_module.action`` (jokers ``*`` autorises).
"""
from __future__ import annotations

from typing import Dict, List, Tuple

# Vocabulaire des actions.
ACTIONS = ["read", "create", "modify", "delete", "approve", "export"]

# domain -> label -> modules -> module -> label + sous-modules -> actions
DOMAINS: Dict[str, Dict] = {
    "gouvernance": {
        "label": "Gouvernance & Administration",
        "modules": {
            "users": {"label": "Utilisateurs", "sub_modules": {"comptes": ACTIONS, "statuts": ["read", "modify"]}},
            "roles": {"label": "Roles & permissions", "sub_modules": {"matrice": ["read", "modify"], "accreditations": ACTIONS}},
            "departments": {"label": "Departements", "sub_modules": {"organisation": ACTIONS, "nomenclature": ["read"], "objective": ACTIONS, "service_meeting": ACTIONS, "project": ACTIONS, "service_request": ACTIONS}},
            "audit": {"label": "Piste d'audit", "sub_modules": {"journal": ["read", "export"]}},
            "communication": {"label": "Communication interne", "sub_modules": {"nomenclature": ["read"], "announcement": ACTIONS, "channel": ACTIONS, "content_report": ACTIONS}},
 # le routeur /qhse (38 endpoints + 3 endpoints publics
 # reconvertis) n'avait AUCUN code. Sous-modules alignes sur les
 # objets reels du routeur: analyse de risque, plan/action de
 # prevention, EPI, accident du travail (declarer = acte en soi),
 # investigation, certification, audit interne, HACCP (plan + CCP
 # = un seul objet, le plan; les enregistrements de controle
 # quotidien sont un objet separate), formation, indicateur,
 # rapport annuel, enregistrements generiques, permis de travail
 # et consultation de la matrice IMDG.
            "qhse": {"label": "QHSE (qualite, hygiene, securite, environnement)", "sub_modules": {"risque": ["create", "modify"], "prevention": ["create", "modify"], "epi": ["create", "modify"], "accident": ["read", "create", "modify"], "investigation": ["read", "create", "modify"], "certification": ["read", "create", "modify"], "audit": ["read", "create", "modify"], "haccp": ["create", "modify"], "controle": ["create", "modify"], "formation": ["read", "create", "modify"], "indicateur": ["create", "modify"], "rapport": ["read"], "enregistrement": ["read", "create", "modify", "delete"], "permis": ["read", "create"], "imdg": ["read"],
 # QHSE approfondi (routeur qhse_deep). Objets reels du systeme
 # de management (evaluation de risque, action corrective, plan d'urgence,
 # environnement, sante au travail, suivi EPI, conformite reglementaire,
 # audit qualite, revue de direction, dechets, securite chimique). QHSE
 # (« qhse.*.* ») porte, AUDITEUR (« qhse.*.read ») lit.
                "nomenclature": ["read"], "risk_assessment": ["read", "create", "modify"],
                "corrective_action": ["read", "create", "modify"], "emergency_plan": ["read", "create", "modify"],
                "environmental": ["read", "create", "modify"], "occupational_health": ["read", "create", "modify"],
                "ppe_tracking": ["read", "create", "modify"], "regulatory_compliance": ["read", "create", "modify"],
                "quality_audit": ["read", "create", "modify"], "management_review": ["read", "create", "modify"],
                "waste_management": ["read", "create", "modify"], "chemical_safety": ["read", "create", "modify"]}},
 # traçabilité bout-en-bout (routeur tracabilite_deep). Couvre
 # la chaine de custody, la genealogie lot/serial, les empreintes documentaires,
 # la géolocalisation, la chaine du froid, les sceaux ISO 17712, les exports
 # réglementaires (SAT/DGI/ANINF/APN/CAMPOST), les horodatages qualifiés
 # eIDAS, les preuves Merkle, les consentements loi Cameroun 2010/041 + RGPD,
 # les logs inaltérables et les politiques de rétention légale OGIC/CGI.
 # Les tables trace_events / trace_audit_logs / trace_access_security /
 # trace_anti_tampering sont logiquement append-only le DELETE du
 # routeur n'est qu'un soft-delete (is_active=False) qui reste
 # detectable par la chaine de hash Merkle.
            "tracabilite": {"label": "Traçabilité bout-en-bout", "sub_modules": {"nomenclature": ["read"],
                "events": ["read", "create", "modify"], "custody_transfers": ["read", "create", "modify"],
                "batch_genealogy": ["read", "create", "modify"], "serial_genealogy": ["read", "create", "modify"],
                "document_hashes": ["read", "create", "modify"], "geolocations": ["read", "create", "modify"],
                "cold_chain": ["read", "create", "modify"], "incidents": ["read", "create", "modify"],
                "regulatory_exports": ["read", "create", "modify"], "audit_logs": ["read", "create", "modify"],
                "timestamps": ["read", "create", "modify"], "signatures": ["read", "create", "modify"],
                "merkle_proofs": ["read", "create", "modify"], "seals": ["read", "create", "modify"],
                "cargo_handoffs": ["read", "create", "modify"], "access_logs": ["read", "create", "modify"],
                "consents": ["read", "create", "modify"], "anti_tampering": ["read", "create", "modify"],
                "retention_policies": ["read", "create", "modify"]}},
            "settings": {"label": "Parametres entreprise", "sub_modules": {"generaux": ["read", "modify"], "communs": ["read", "modify"]}},
 # juridique (routeur juridique) : contrats a valeur documentaire
 # (baux, concessions, partenariats), contentieux et echeances/preavis.
 # Pas de delete : un contrat resilie est conserve, jamais efface.
            "juridique": {"label": "Juridique & contrats", "sub_modules": {"contrats": ["read", "create", "modify"], "contentieux": ["read", "create", "modify"], "echeances": ["read"]}},
 # reseau d'agences / succursales / extensions (routeur agences).
 # « agences » = CRUD du referentiel, « pilotage » = dashboards et
 # comparatif inter-agences, « comptes » = affectation des utilisateurs.
 # Tout collaborateur peut changer d'agence active (contexte propre) ;
 # ces codes ne concernent que l'administration du reseau.
            "agences": {"label": "Agences & succursales", "sub_modules": {"agences": ACTIONS, "pilotage": ["read"], "comptes": ["read", "modify"]}},
        },
    },
    "finance": {
        "label": "Finance & Comptabilite",
        "modules": {
 # le routeur /finance expose plan comptable, exercices,
 # bilans et comptes de resultat des realites metier qui n'avaient
 # encore AUCUN code dans le catalogue (le routeur etait en auth
 # simple faute de droit applicable). Plutot que de les plaquer de
 # force sur « journal », sous-modules dedies, alignes sur les
 # ecrans. bilan etendu car creer/modifier un bilan est distinct de
 # l'approuver.
            "comptabilite": {"label": "Comptabilite SYSCOHADA", "sub_modules": {"journal": ACTIONS, "grand_livre": ["read", "export"], "balance": ["read", "export"], "bilan": ["read", "create", "modify", "approve", "export"], "lettrage": ["read", "modify"], "plan_comptable": ["read", "create", "modify"], "exercice": ["read", "create", "modify", "approve"], "compte_resultat": ["read", "create", "modify"],
 # comptabilite approfondie (routeur comptabilite_deep). Objets
 # reels du departement (comabilite analytique, piste d'audit, rapprochement
 # bancaire, controle budgetaire, amortissements, actifs immobilises,
 # conventions intragroupe, comptes de paie, provisions, declaration fiscale,
 # comptes de tresorerie) plus la nomenclature. DIRECTEUR_FINANCIER et
 # CHEF_COMPTABLE (« comptabilite.*.* ») pilotent, COMPTABLE garde sa liste
 # explicite, AUDITEUR (« comptabilite.*.read ») lit.
                "nomenclature": ["read"], "analytical_accounting": ["read", "create", "modify"],
                "audit_trail": ["read", "create", "modify"], "bank_reconciliation": ["read", "create", "modify"],
                "budget_control": ["read", "create", "modify"], "depreciation": ["read", "create", "modify"],
                "fixed_asset": ["read", "create", "modify"], "intercompany": ["read", "create", "modify"],
                "payroll_accounts": ["read", "create", "modify"], "provision": ["read", "create", "modify"],
                "tax_declaration": ["read", "create", "modify"], "treasury_accounts": ["read", "create", "modify"]}},
            "tresorerie": {"label": "Tresorerie", "sub_modules": {"mouvement": ACTIONS, "rapprochement": ["read", "modify"],
 # finance/tresorerie approfondie (routeur finance_deep). Objets
 # reels de la direction financiere (garantie bancaire, gestion budgetaire,
 # cash pooling, ligne de credit, note de frais, previsionnel, gestion FX,
 # suivi des investissements, comptabilite de credit-bail, echeancier de
 # paiement, caisse menue, alertes de tresorerie) plus la nomenclature.
 # DIRECTEUR_FINANCIER (« tresorerie.*.* ») pilote, CHEF_COMPTABLE et
 # AUDITEUR (« tresorerie.*.read ») lisent, CAISSIER garde sa liste explicite.
                "nomenclature": ["read"], "bank_guarantee": ["read", "create", "modify"],
                "budget_management": ["read", "create", "modify"], "cash_pooling": ["read", "create", "modify"],
                "credit_facility": ["read", "create", "modify"], "expense_report": ["read", "create", "modify"],
                "financial_forecast": ["read", "create", "modify"], "fx_management": ["read", "create", "modify"],
                "investment_tracking": ["read", "create", "modify"], "lease_accounting": ["read", "create", "modify"],
                "payment_scheduling": ["read", "create", "modify"], "petty_cash": ["read", "create", "modify"],
                "treasury_alerts": ["read", "create", "modify"]}},
            "facturation": {"label": "Facturation", "sub_modules": {"facture": ACTIONS, "devis": ACTIONS, "avoir": ACTIONS}},
 # declarations + modify: une declaration fiscale se corrige avant
 # d'être depotree; le depot lui-meme reste l'approve (501 tant que
 # GUCE/SYDONIA n'existe pas batches precedents).
            "fiscalite": {"label": "Fiscalite (CEMAC)", "sub_modules": {"tva": ["read", "modify", "approve", "export"], "declarations": ["read", "create", "modify", "approve", "export"]}},
            "immobilisations": {"label": "Immobilisations", "sub_modules": {"actif": ACTIONS, "amortissement": ["read", "create", "modify"]}},
        },
    },
    "operations": {
        "label": "Operations portuaires & logistiques",
        "modules": {
 # sous-modules dedies a l'activite reelle du quai
 # (navires, arrimage, moyens, reservations, connaissements, frais
 # portuaires, dockers) les plaquer sur « escale » aurait ete du
 # bricolage et un wildcard acconage.*.* sans nuance.
            "acconage": {"label": "Acconage", "sub_modules": {"escale": ACTIONS, "manifeste": ["read", "create", "modify"], "stevedoring": ACTIONS, "navire": ["read", "create", "modify"], "stowage": ["read", "create", "modify", "approve"], "moyen": ["read", "create", "modify"], "reservation": ["create", "modify"], "conteneur": ["create", "modify"], "connaissement": ["read", "create", "modify", "delete"], "packing_list": ["read", "create"], "frais": ["read", "create", "modify"], "nettoyage": ["create", "modify"], "dockers": ["read", "create", "modify", "delete", "approve"]}},
            "transit": {"label": "Transit & Douane", "sub_modules": {"dossier": ACTIONS, "declaration": ACTIONS, "tarification": ["read", "modify", "approve"],
 # transit-douane approfondi (routeur transit_deep). Sous-modules
 # alignes sur les objets reels du circuit (regime, valeur, droits,
 # inspection, garantie, classification SH, marchandise prohibee,...).
 # Tous en lecture/creation/modification; TRANSIT_PRINCIPAL (« transit.*.* »)
 # pilote, DECLARANT garde sa liste explicite, AUDITEUR (« transit.*.read ») lit.
                "nomenclature": ["read"], "customs_regime": ["read", "create", "modify"],
                "customs_valuation": ["read", "create", "modify"], "duty_payment": ["read", "create", "modify"],
                "export_declaration": ["read", "create", "modify"], "physical_inspection": ["read", "create", "modify"],
                "transit_guarantee": ["read", "create", "modify"], "bonded_warehouse": ["read", "create", "modify"],
                "hs_classification": ["read", "create", "modify"], "origin_certificate": ["read", "create", "modify"],
                "prohibited_good": ["read", "create", "modify"], "trader_registration": ["read", "create", "modify"],
                "tariff_reference": ["read", "create", "modify"]}},
            "magasin": {"label": "Magasin (WMS)", "sub_modules": {"stock": ["read", "create", "modify", "delete", "approve"], "mouvement": ACTIONS, "inventaire": ["read", "create", "modify", "approve"], "picking": ["read", "create", "modify"],
 # WMS approfondi (routeur magasin_deep). Registres reels du
 # depot (catalogue article/fournisseur, peremption FEFO, serial/lot,
 # controle qualite, retours, consignation, valorisation, alertes,
 # analytic). CHEF_MAGASIN (« magasin.*.* ») pilote, MAGASINIER garde sa
 # liste explicite sans validation, AUDITEUR (« magasin.*.read ») lit.
                "nomenclature": ["read"], "article_catalog": ["read", "create", "modify", "delete"],
                "supplier_catalog": ["read", "create", "modify"], "packing_unit": ["read", "create", "modify"],
                "expiry_tracking": ["read", "create", "modify"], "serial_tracking": ["read", "create", "modify"],
                "consignment_stock": ["read", "create", "modify"], "quality_control": ["read", "create", "modify"],
                "returns_management": ["read", "create", "modify"], "stock_alert": ["read", "create", "modify"],
                "stock_valuation": ["read", "create", "modify"], "purchase_order": ["read", "create", "modify"],
                "wms_analytics": ["read", "create", "modify"],
 # Nantissements (tierce detention / financement BGF) : le stock porte
 # est gele dans le silo tant que le financement n'est pas leve.
                "nantissement": ACTIONS}},
            "port": {"label": "Operations portuaires", "sub_modules": {"quai": ACTIONS, "pesee": ["read", "create"], "zone": ACTIONS,
 # operations portuaires approfondies (routeur port_deep). Registres
 # reels de l'escale et du terminal (soutage/bunkering, plan de chargement,
 # surestarie demurrage, releve de tirant d'eau, laissez-pour-circle gate pass,
 # pilotage, equipements de quai, equipe de manutention, tally, remorquage,
 # dechets navires, parc/yard) plus registre navires et nomenclature.
 # CHEF_EXPLOITATION (« port.*.* ») pilote le terminal, AUDITEUR
 # (« port.*.read ») lit. Les codes historiques quai/pesee/zone restent.
                "nomenclature": ["read"], "vessel_registry": ["read"], "bunkering": ["read", "create", "modify"],
                "cargo_plan": ["read", "create", "modify"], "demurrage": ["read", "create", "modify"],
                "draft_survey": ["read", "create", "modify"], "gate_pass": ["read", "create", "modify"],
                "pilotage": ["read", "create", "modify"], "quay_equipment": ["read", "create", "modify"],
                "stevedoring_crew": ["read", "create", "modify"], "tally": ["read", "create", "modify"],
                "towage": ["read", "create", "modify"], "vessel_waste": ["read", "create", "modify"],
                "yard": ["read", "create", "modify"]}},
 # maintenance industrielle experte (routeur maintenance_deep).
 # Coverage asset-intense: actif technique hiérarchique › composant › BOM ›
 # pièce (catalogue OEM/aftermarket/reconditionné) › pièce sérialisée singleton
 # (injecteur common-rail, roulement, courroie) › stock/mouvement › FMEA
 # (G×O×D) › plan préventif/conditionnel/prédictif › OT curatif/évolutif ›
 # RCA (5 pourquoi, Ishikawa, arbre de défaut) › révision (overhaul) ›
 # graissage › condition monitoring (vibration/thermographie/huile/ultrason) ›
 # capteurs IoT (Modbus/MQTT/OPC-UA/LoRa) › modèles prédictifs (Weibull, Bayes,
 # random forest) › KPI fiabilité (MTBF/MTTR/MTTF/OEE) › inspections
 # réglementaires ANINF/Inspection Travail/APN › budget › prestataires habilités.
 # CHEF_MAITENANCE (« maintindustrielle.*.* ») pilote, TECHNICIEN
 # saisit ses OT, AUDITEUR (« maintindustrielle.*.read ») lit.
            "maintindustrielle": {"label": "Maintenance industrielle", "sub_modules": {"nomenclature": ["read"],
                "assets": ["read", "create", "modify"], "components": ["read", "create", "modify"],
                "spare_parts": ["read", "create", "modify"], "bill_of_material": ["read", "create", "modify"],
                "serialized_parts": ["read", "create", "modify"], "inventory": ["read", "create", "modify"],
                "movements": ["read", "create", "modify"], "failure_modes": ["read", "create", "modify"],
                "plans": ["read", "create", "modify"], "tasks": ["read", "create", "modify"],
                "work_orders": ["read", "create", "modify"], "asset_failures": ["read", "create", "modify"],
                "wo_parts": ["read", "create", "modify"], "wo_labours": ["read", "create", "modify"],
                "wo_tools": ["read", "create", "modify"], "root_causes": ["read", "create", "modify"],
                "overhauls": ["read", "create", "modify"], "lubrication": ["read", "create", "modify"],
                "condition_readings": ["read", "create", "modify"], "sensors": ["read", "create", "modify"],
                "predictive_models": ["read", "create", "modify"], "reliability_kpis": ["read", "create", "modify"],
                "inspections": ["read", "create", "modify"], "budgets": ["read", "create", "modify"],
                "vendors": ["read", "create", "modify"]}},
        },
    },
 # Departement autonome: l'amenagement portuaire n'est pas l'exploitation
 # du quai. Le module porte les objets juridiques reels du circuit
 # camerounais (schema directeur APN; programmation: fiche technique, visa
 # de maturite (decret 2018/0492), PIP/CDMT, engagement vise par le controle
 # financier; marches COLIFE/CIP
 # et PPP loi 2023/008, titres domaniaux, concessions, ouvrages, dragage,
 # autorisations EIES). Pas de « delete » sur les pieces a valeur
 # documentaire: un schema directeur est abroge, une fiche technique annulee,
 # une concession resilie jamais efface. Le sous-module « place » ne porte
 # pas de delete pour la meme raison: ports_cameroun est le referentiel
 # national partage (tarification, perimetres, terminaux), une place qui sort
 # du perimetre est desactivee (est_actif), pas detruite.
    "amenagement_portuaire": {
        "label": "Amenagement portuaire & domaine public",
        "modules": {
            "amenagement": {"label": "Amenagement portuaire (Douala, Kribi, Limbe)", "sub_modules": {"place": ["read", "create", "modify"], "schema_directeur": ["read", "create", "modify", "approve", "export"], "projet": ACTIONS, "programmation": ["read", "create", "modify", "approve", "export"], "marche": ACTIONS, "titre_domanial": ACTIONS, "concession": ["read", "create", "modify", "approve", "export"], "infrastructure": ACTIONS, "dragage": ACTIONS, "autorisation": ["read", "create", "modify", "approve", "export"],
 # du departement (routeur amenagement_extra_deep):
 # registres operationnels reels du domaine. Chaque objet est une
 # piece a valeur documentaire -> le routeur garde le DELETE sous
 # le code « modify » (corriger, jamais effacer), d'ou read/create/
 # modify seulement. CHEF_AMENAGEMENT_PORTUAIRE (« amenagement.*.* »)
 # pilote, INGENIEUR et AUDITEUR (« amenagement.*.read ») consultent.
                "nomenclature": ["read"],
                "construction_tracking": ["read", "create", "modify"],
                "infrastructure_maintenance": ["read", "create", "modify"],
                "port_security_isps": ["read", "create", "modify"],
                "port_pricing": ["read", "create", "modify"],
                "activity_report": ["read", "create", "modify"],
                "domain_cartography": ["read", "create", "modify"],
                "archive_management": ["read", "create", "modify"],
                "development_kpi": ["read", "create", "modify"]}},
        },
    },
    "transport": {
        "label": "Transport & Flotte",
        "modules": {
            "transport": {"label": "Transport", "sub_modules": {"mission": ACTIONS, "dispatch": ["read", "create", "modify", "approve"], "epod": ["read", "create", "modify"], "carburant": ACTIONS, "chat_ops": ["read", "create"],
 # transport approfondi (routeur transport_deep). Registres reels
 # de l'exploitation du fret (plan de tournee, convoi, matieres dangereuses
 # ADR, facturation fret, checkpoint, penalites, assurance marchandise,
 # sous-traitant, registre/documentation vehicule, dispositif GPS, KPI de
 # performance) plus la nomenclature. CHEF_PARC (« transport.*.* ») pilote
 # le fret, DISPATCHER garde sa liste explicite missions/tournees, AUDITEUR
 # (« transport.*.read ») lit.
                "nomenclature": ["read"], "route_plan": ["read", "create", "modify"],
                "convoy": ["read", "create", "modify"], "dangerous_goods": ["read", "create", "modify"],
                "freight_billing": ["read", "create", "modify"], "checkpoint": ["read", "create", "modify"],
                "penalty": ["read", "create", "modify"], "cargo_insurance": ["read", "create", "modify"],
                "subcontractor": ["read", "create", "modify"], "vehicle_registry": ["read", "create", "modify"], "incident": ["read", "create", "modify"],
                "vehicle_document": ["read", "create", "modify"], "gps_device": ["read", "create", "modify"],
                "performance_kpi": ["read", "create", "modify"]}},
            "parc": {"label": "Parc vehicules", "sub_modules": {"flotte": ACTIONS, "maintenance": ACTIONS, "documents": ["read", "create", "modify"],
 # parc approfondie (routeur parc_deep). Gestion complete du
 # cycle vehicule (inventaire,/immatriculation, visite technique, pneus,
 # pieces detachees, consommation carburant, sinistre assurance, atelier,
 # analyse cout, cycle de vie). CHEF_PARC (« parc.*.* ») pilote.
                "nomenclature": ["read"], "vehicle_inventory": ["read", "create", "modify"],
                "registration_tracking": ["read", "create", "modify"], "technical_visit": ["read", "create", "modify"],
                "tyre_management": ["read", "create", "modify"], "spare_part": ["read", "create", "modify"],
                "fuel_consumption": ["read", "create", "modify"], "insurance_claim": ["read", "create", "modify"],
                "workshop_scheduling": ["read", "create", "modify"], "cost_analysis": ["read", "create", "modify"],
                "vehicle_lifecycle": ["read", "create", "modify"]}},
            "gps": {"label": "Suivi GPS", "sub_modules": {"tracking": ["read"], "alertes": ["read", "modify"]}},
 # Modules multi-modaux (routeurs
 # transport multimodal): aerien (transport aeré fret), ferroviaire,
 # fluvial, et logistique 3PL. Sous-modules alignes sur les objets reels de
 # chaque mode. CHEF_PARC (« aerien/ferroviaire/fluvial/log3pl.*.* ») pilote le
 # fret multi-modal, AUDITEUR (« *.read ») lit. Nomenclature en lecture seule.
            "aerien": {"label": "Transport aerien (fret)", "sub_modules": {"nomenclature": ["read"],
                "awb": ["read", "create", "modify"], "cargo": ["read", "create", "modify"],
                "crew": ["read", "create", "modify"], "dgr": ["read", "create", "modify"],
                "fleet": ["read", "create", "modify"], "flightops": ["read", "create", "modify"],
                "handling": ["read", "create", "modify"], "mro": ["read", "create", "modify"],
                "security": ["read", "create", "modify"], "slots": ["read", "create", "modify"],
                "tariffs": ["read", "create", "modify"], "uld": ["read", "create", "modify"]}},
            "ferroviaire": {"label": "Transport ferroviaire", "sub_modules": {"nomenclature": ["read"],
                "consistency": ["read", "create", "modify"], "corridors": ["read", "create", "modify"],
                "locomotive_fleet": ["read", "create", "modify"], "maintenance": ["read", "create", "modify"],
                "rail_terminals": ["read", "create", "modify"], "safety": ["read", "create", "modify"],
                "shunting_yards": ["read", "create", "modify"], "tariffs": ["read", "create", "modify"],
                "tracking": ["read", "create", "modify"], "train_paths": ["read", "create", "modify"],
                "wagon_fleet": ["read", "create", "modify"], "waybills": ["read", "create", "modify"]}},
            "fluvial": {"label": "Transport fluvial", "sub_modules": {"nomenclature": ["read"],
                "barge_fleet": ["read", "create", "modify"], "bulk": ["read", "create", "modify"],
                "depth": ["read", "create", "modify"], "locks": ["read", "create", "modify"],
                "positions": ["read", "create", "modify"], "safety": ["read", "create", "modify"],
                "tariffs": ["read", "create", "modify"], "terminals": ["read", "create", "modify"],
                "tow_fleet": ["read", "create", "modify"], "waybills": ["read", "create", "modify"]}},
            "log3pl": {"label": "Logistique 3PL", "sub_modules": {"nomenclature": ["read"],
                "billing": ["read", "create", "modify"], "contracts": ["read", "create", "modify"],
                "controltower": ["read", "create", "modify"], "crossdock": ["read", "create", "modify"],
                "pickpack": ["read", "create", "modify"], "reverse": ["read", "create", "modify"],
                "slakpi": ["read", "create", "modify"], "subcontractors": ["read", "create", "modify"],
                "valuation": ["read", "create", "modify"], "warehouses": ["read", "create", "modify"]}},
 # pipeline, courier express, chaine du froid, convoi exceptionnel.
            "pipeline": {"label": "Pipeline oleoduc-gazoduc", "sub_modules": {"nomenclature": ["read"],
                "sections": ["read", "create", "modify"], "pump_stations": ["read", "create", "modify"],
                "storage_tanks": ["read", "create", "modify"], "metering_points": ["read", "create", "modify"],
                "product_batches": ["read", "create", "modify"], "pressure_readings": ["read", "create", "modify"],
                "leak_detections": ["read", "create", "modify"], "maintenance_works": ["read", "create", "modify"],
                "injection_campaigns": ["read", "create", "modify"], "ship_nominations": ["read", "create", "modify"]}},
            "courier": {"label": "Courier messagerie express", "sub_modules": {"nomenclature": ["read"],
                "parcels": ["read", "create", "modify"], "waybills": ["read", "create", "modify"],
                "hubs": ["read", "create", "modify"], "delivery_zones": ["read", "create", "modify"],
                "routes": ["read", "create", "modify"], "couriers": ["read", "create", "modify"],
                "pods": ["read", "create", "modify"], "slas": ["read", "create", "modify"],
                "lockers": ["read", "create", "modify"], "vehicules": ["read", "create", "modify"],
                "tarifs": ["read", "create", "modify"], "exceptions": ["read", "create", "modify"]}},
            "coldchain": {"label": "Chaine du froid", "sub_modules": {"nomenclature": ["read"],
                "chambers": ["read", "create", "modify"], "reefers": ["read", "create", "modify"],
                "loggers": ["read", "create", "modify"], "products": ["read", "create", "modify"],
                "excursions": ["read", "create", "modify"], "vaccin_batches": ["read", "create", "modify"],
                "haccp_records": ["read", "create", "modify"], "defrost_cycles": ["read", "create", "modify"],
                "energy_meters": ["read", "create", "modify"], "transport_legs": ["read", "create", "modify"]}},
            "heavylift": {"label": "Convoi exceptionnel / Heavy-lift", "sub_modules": {"nomenclature": ["read"],
                "projects": ["read", "create", "modify"], "cranes": ["read", "create", "modify"],
                "modular_trailers": ["read", "create", "modify"], "route_surveys": ["read", "create", "modify"],
                "lift_plans": ["read", "create", "modify"], "permits": ["read", "create", "modify"],
                "escorts": ["read", "create", "modify"], "lashings": ["read", "create", "modify"],
                "ballasts": ["read", "create", "modify"], "rigging_methods": ["read", "create", "modify"]}},
        },
    },
    "ressources_humaines": {
        "label": "Ressources Humaines",
        "modules": {
            "rh": {"label": "Administration du personnel", "sub_modules": {"employes": ACTIONS, "contrat": ACTIONS, "monitoring": ["read", "modify"],
 # RH approfondie (routeur rh_deep). Fonctions RH reelles
 # (recrutement,entretien d'evaluation, gestion des sorties, disciplinaire,
 # Avantages, masse salariale/planning, organisation, competences, formation,
 # contingent conges, reporting HR, badgeage). ADMIN_RH (« rh.*.* ») pilote,
 # CHEF_DEPARTEMENT garde son perimetre, AUDITEUR ne lit pas rh (hors scope).
                "nomenclature": ["read"], "recruitment": ["read", "create", "modify"],
                "performance_review": ["read", "create", "modify"], "exit_management": ["read", "create", "modify"],
                "disciplinary": ["read", "create", "modify"], "benefits": ["read", "create", "modify"],
                "workforce_planning": ["read", "create", "modify"], "org_chart": ["read", "create", "modify"],
                "skills_matrix": ["read", "create", "modify"], "training": ["read", "create", "modify"],
                "leave_quota": ["read", "create", "modify"], "hr_reports": ["read", "create", "modify"],
                "attendance_device": ["read", "create", "modify"], "contract_management": ["read", "create", "modify"],
 # Delegations / suppleance (routeur delegations.py) : le suppleant herite
 # des droits granulaires du titulaire pendant la periode (require_perm).
                "delegation": ["read", "create", "modify"]}},
            "paie": {"label": "Paie & declarations", "sub_modules": {"bulletin": ACTIONS, "declarations_sociales": ["read", "create", "approve", "export"]}},
            "conges": {"label": "Conges & presences", "sub_modules": {"demande": ["read", "create", "approve"], "pointage": ["read", "create"]}},
        },
    },
    "commerce": {
        "label": "Achats & Commerce",
        "modules": {
            "achats": {"label": "Achats", "sub_modules": {"commande": ACTIONS, "reception": ACTIONS,
 # chaine complete d'achats (routeur acquisition) : consultation
 # (appels d'offres, cahiers des charges, offres, comparatifs),
 # contrats-cadres, litiges fournisseurs et evaluations.
                "consultation": ACTIONS, "contrat_cadre": ACTIONS, "litige": ACTIONS,
                "evaluation": ["read", "create", "modify"]}},
            "fournisseurs": {"label": "Fournisseurs", "sub_modules": {"referentiel": ACTIONS}},
            "cotations": {"label": "Cotation & devis", "sub_modules": {"cotation": ACTIONS}},
 # Portail client B2B (routeur b2b_deep). Registres propres de la relation
 # commerciale en libre-service client (reservation d'acheminement, suivi
 # contractuel et accords tarifaires, limite de credit, echange de documents,
 # demande de service, reclamation/litige, enquete de satisfaction, rapport de
 # compte, onboarding client, pilotage SLA) plus la nomenclature. RESPONSABLE_
 # COMMERCIAL (« b2b.*.* ») pilote le portail; les clients externes ne sont pas
 # des roles systeme seeds ici (authentification portail distincte).
            "b2b": {"label": "Portail client B2B", "sub_modules": {"nomenclature": ["read"],
                "shipment_booking": ["read", "create", "modify"], "contract_tracking": ["read", "create", "modify"],
                "pricing_agreement": ["read", "create", "modify"], "credit_limit": ["read", "create", "modify"],
                "document_exchange": ["read", "create", "modify"], "service_request": ["read", "create", "modify"],
                "claim_dispute": ["read", "create", "modify"], "satisfaction_survey": ["read", "create", "modify"],
                "account_report": ["read", "create", "modify"], "client_onboarding": ["read", "create", "modify"],
                "sla_management": ["read", "create", "modify"]}},
        },
    },
 # Customer service (routeur customer_service) : demandes de retrait
 # client - saisie (portail B2B ou CS), verification solvabilite et
 # validation par le CS, execution magasin et bon de livraison
 # multi-signataires. Plusieurs agents CS peuvent etre habilites par
 # accreditation (sous-module / perimetre) sans changer de role.
    "service_client": {
        "label": "Customer service",
        "modules": {
            "service_client": {"label": "Demandes client", "sub_modules": {
                "commandes": ACTIONS, "transport": ACTIONS,
                "reclamations": ACTIONS, "pilotage": ["read"]}},
        },
    },
 # Supply chain (routeur supply_chain) : vue consolidee de la chaine
 # fournisseur -> reception -> stock -> demande client -> transport,
 # KPIs calcules sur donnees reelles et CRUD des commandes fournisseur
 # manuelles (le reapprovisionnement automatique reste sous achats.*).
    "supply_chain": {
        "label": "Supply chain",
        "modules": {
            "supply_chain": {"label": "Chaine logistique", "sub_modules": {"pilotage": ["read"], "commandes": ACTIONS}},
        },
    },
 # Consoles de plateforme (SaaS operateur). Ces quatre modules ne sont PAS un
 # perimetre metier: ils sont reservees au proprietaire de la plateforme
 # (SUPER_ADMIN, niveau 0) et a l'administrateur de l'entreprise locataire
 # (ADMIN_ENTREPRISE, niveau 1). Le moteur d'autorisation (permissions.py)
 # fait BYPASSER les niveaux 0/1: ces routes leurs sont donc ouvertes sans
 # ligne « permissions » accordee, et FERMEES (403) a tout role metier
 # (niveaux 2/3). Volonte explicite, pas un oubli: aucun ROLE_GRANTS metier
 # ne porte ces codes. Ils sont declares ici pour que la table « permissions »,
 # la matrice d'admin et GET /permissions/catalog les rendent VISIBLES et
 # auditable, non pour etre grantes a un departement.
    "plateforme": {
        "label": "Console plateforme (reserves SuperAdmin / Admin-entreprise)",
        "modules": {
            "admin": {"label": "Administration SaaS (tenant)", "sub_modules": {"nomenclature": ["read"],
                "api_key": ["read", "create", "modify"], "api_token": ["read", "create", "modify"],
                "billing_engine": ["read", "create", "modify"],
                "billing_invoice": ["read", "create", "modify"],
                "data_migration": ["read", "create", "modify"], "data_residency": ["read", "create", "modify"],
                "dns_record": ["read", "create", "modify"], "domain_config": ["read", "create", "modify"],
                "feature_entitlement": ["read", "create", "modify"],
                "feature_flag": ["read", "create", "modify"],
                "impersonation_log": ["read", "create", "modify"],
                "integration_webhook": ["read", "create", "modify"],
                "onboarding_step": ["read", "create", "modify"],
                "onboarding_wizard": ["read", "create", "modify"], "rate_limit": ["read", "create", "modify"],
                "subscription_plan": ["read", "create", "modify"],
                "support_ticket": ["read", "create", "modify"], "tenant_backup": ["read", "create", "modify"],
                "tenant_invite": ["read", "create", "modify"],
                "uptime_monitoring": ["read", "create", "modify"],
                "usage_analytics": ["read", "create", "modify"],
                "usage_metering": ["read", "create", "modify"],
                "usage_quota": ["read", "create", "modify"],
                "webhook": ["read", "create", "modify"],
                "white_label": ["read", "create", "modify"],
                "white_label_config": ["read", "create", "modify"]}},
            "superadmin": {"label": "Console super administrateur", "sub_modules": {"nomenclature": ["read"],
                "access_review": ["read", "create", "modify"], "audit_log_review": ["read", "create", "modify"],
                "compliance_dashboards": ["read", "create", "modify"],
                "data_retention": ["read", "create", "modify"], "disaster_recovery": ["read", "create", "modify"],
                "incident_response": ["read", "create", "modify"], "license_key": ["read", "create", "modify"],
                "license_management": ["read", "create", "modify"], "migration_run": ["read", "create", "modify"],
                "partner_network": ["read", "create", "modify"], "platform_alert": ["read", "create", "modify"],
                "platform_audit": ["read", "create", "modify"],
                "revenue_analytics": ["read", "create", "modify"], "system_config": ["read", "create", "modify"],
                "system_parameter": ["read", "create", "modify"]}},
            "dashboard": {"label": "Tableau de bord transverse", "sub_modules": {"nomenclature": ["read"],
                "activity_feed": ["read", "create", "modify"], "calendar_agenda": ["read", "create", "modify"],
                "document_center": ["read", "create", "modify"], "financial_summary": ["read", "create", "modify"],
                "integration_status": ["read", "create", "modify"], "module_health": ["read", "create", "modify"],
                "operational_alerts": ["read", "create", "modify"], "quick_actions": ["read", "create", "modify"],
                "task_center": ["read", "create", "modify"], "team_performance": ["read", "create", "modify"], "alert_rule": ["read", "create", "modify"], "operational_kpi": ["read", "create", "modify"], "refresh_job": ["read", "create", "modify"], "saved_view": ["read", "create", "modify"], "scorecard": ["read", "create", "modify"]}},
            "reports": {"label": "BI & analytique", "sub_modules": {"nomenclature": ["read"],
                "anomaly_detection": ["read", "create", "modify"], "benchmark": ["read", "create", "modify"],
                "cohort_analysis": ["read", "create", "modify"], "custom_dashboard": ["read", "create", "modify"],
                "data_warehouse": ["read", "create", "modify"], "drill_down": ["read", "create", "modify"],
                "export_reports": ["read", "create", "modify"], "kpi_definition": ["read", "create", "modify"],
                "predictive_analytics": ["read", "create", "modify"], "regulatory_report": ["read", "create", "modify"],
                "scorecard": ["read", "create", "modify"], "scheduled_report": ["read", "create", "modify"], "report_template": ["read", "create", "modify"], "data_export": ["read", "create", "modify"], "ad_hoc_query": ["read", "create", "modify"], "olap_cube": ["read", "create", "modify"]}},
        },
    },
 # Escalades transverses (moteur generique app/services/escalation_service).
 # Le module est declare shared (DEFAULT_SHARED_MODULES) : tout utilisateur
 # authentifie lit les dossiers le concernant ; la GESTION (policies, scan)
 # est de plus gatee par role_level <= 2 dans le routeur.
    "escalades": {
        "label": "Escalades & suivi des actions en retard",
        "modules": {
            "escalades": {"label": "Escalades", "sub_modules": {
                "politiques": ACTIONS,
                "dossiers": ["read", "modify"],
                "scan": ["create"],
            }},
        },
    },
}

# Roles metier granulaires (systemes, company_id=NULL). Chaque entree:
# (nom, niveau, description, [codes de permission])
# Niveaux: 2 = Chef de departement, 3 = utilisateur operateur.
ROLE_GRANTS: List[Tuple[str, int, str, List[str]]] = [
    ("DIRECTEUR_FINANCIER", 2, "Direction financiere : pilotage et validation de tous les modules finance", [
        "comptabilite.*.*", "tresorerie.*.*", "facturation.*.*", "fiscalite.*.*",
        "immobilisations.*.*", "achats.commande.approve",
        "juridique.*.*",
 # Le reseau d'agences engage des centres de couts et du CA par site:
 # le DAF lit le comparatif inter-agences, sans administrer le reseau.
        "agences.pilotage.read",
 # Lecture transverse des achats (engagements de depenses).
        "achats.*.read",
 # L'engagement des credits d'investissement passe par la fiche technique
 # visa de maturite puis le visa du controle financier: le DAF instruit
 # la ligne et l'approuve, il ne gere ni les travaux ni le domaine.
        "amenagement.projet.read", "amenagement.marche.read",
        "amenagement.concession.read", "amenagement.programmation.read",
        "amenagement.programmation.approve", "amenagement.programmation.export",
 # La synthese et les formulaires lisent le referentiel des places: sans
 # ce code, un DAF qui ouvre le departement verrait des listes vides.
        "amenagement.place.read",
 # BI/analytique et dashboards transverses: la direction financiere
 # pilote les rapports planifies, modeles et exports.
        "reports.scheduled_report.read", "reports.scheduled_report.create", "reports.scheduled_report.modify", "reports.report_template.read", "reports.report_template.create", "reports.report_template.modify", "reports.data_export.read", "reports.data_export.create", "reports.data_export.modify", "reports.ad_hoc_query.read", "reports.ad_hoc_query.create", "reports.ad_hoc_query.modify", "reports.olap_cube.read", "reports.olap_cube.create", "reports.olap_cube.modify",
        "dashboard.alert_rule.read", "dashboard.alert_rule.create", "dashboard.alert_rule.modify", "dashboard.operational_kpi.read", "dashboard.operational_kpi.create", "dashboard.operational_kpi.modify", "dashboard.refresh_job.read", "dashboard.refresh_job.create", "dashboard.refresh_job.modify", "dashboard.saved_view.read", "dashboard.saved_view.create", "dashboard.saved_view.modify", "dashboard.scorecard.read", "dashboard.scorecard.create", "dashboard.scorecard.modify",
 # Nantissements (tierce detention / financements BGF) : le DAF suit
 # les encours de financement - lecture seule.
        "magasin.nantissement.read",
 # Lecture de la chaine consolidee (pipeline, KPIs, flux) pour la
 # direction financiere.
       "supply_chain.pilotage.read", "supply_chain.commandes.read",
    ]),
    ("CHEF_COMPTABLE", 2, "Chef comptable : voir et valider tout le departement comptable", [
        "comptabilite.*.*", "tresorerie.*.read", "tresorerie.mouvement.approve",
        "facturation.*.read", "facturation.facture.approve", "facturation.*.export",
        "facturation.facture.create", "facturation.facture.modify",
        "fiscalite.*.read", "fiscalite.declarations.create", "fiscalite.declarations.modify",
        "fiscalite.declarations.approve", "immobilisations.*.read",
        "reports.scheduled_report.read", "reports.report_template.read", "reports.data_export.read", "reports.ad_hoc_query.read", "reports.olap_cube.read",
    ]),
    ("COMPTABLE", 3, "Comptable : saisie et consultation de ses ecritures", [
        "comptabilite.journal.read", "comptabilite.journal.create", "comptabilite.journal.modify",
        "comptabilite.grand_livre.read", "comptabilite.balance.read", "comptabilite.lettrage.read",
        "comptabilite.lettrage.modify",
 # le comptable consulte le plan et les exercices, corrige
 # reglements et factures, telecharge les PDF mais ne valide
 # (journal.approve), ne clot pas l'exercice et ne signe pas.
        "comptabilite.plan_comptable.read", "comptabilite.exercice.read",
        "tresorerie.mouvement.read", "tresorerie.mouvement.create", "tresorerie.mouvement.modify",
        "facturation.facture.read", "facturation.facture.create", "facturation.facture.modify",
        "facturation.facture.export", "fiscalite.tva.read",
        "reports.scheduled_report.read", "reports.report_template.read", "reports.data_export.read", "reports.ad_hoc_query.read", "reports.olap_cube.read",
    ]),
    ("CAISSIER", 3, "Caissier : encaissements, reglements et soldes de tresorerie", [
        "tresorerie.mouvement.read", "tresorerie.mouvement.create", "tresorerie.mouvement.modify",
        "facturation.facture.read",
    ]),
    ("AUDITEUR", 3, "Auditeur : lecture transversale, aucune ecriture", [
        "comptabilite.*.read", "tresorerie.*.read", "facturation.*.read",
        "fiscalite.*.read", "juridique.*.read",
        "transport.*.read", "magasin.*.read", "transit.*.read", "audit.journal.read",
 # Lecture transversale des operations du terminal (routeur port_deep).
        "port.*.read",
 # Lecture transversale du fret multi-modal (routeurs *_deep transport).
        "aerien.*.read", "ferroviaire.*.read", "fluvial.*.read", "log3pl.*.read",
 # pipeline, courier, coldchain, heavylift (lecture seule).
        "pipeline.*.read", "courier.*.read", "coldchain.*.read", "heavylift.*.read",
 # maintenance industrielle + traçabilité bout-en-bout
 # (lecture transversale; les tables append-only tracabilite sont
 # tracables par nature, lire n'altère pas la chaine de hash).
        "maintindustrielle.*.read", "tracabilite.*.read",
 # meme lecture transversale sur le QHSE (rapports annuels
 # includes), sans jamais d'ecriture.
        "qhse.*.read",
 # L'auditeur verifie le domaine: lire les pieces a valeur (programmation,
 # marches, titres, concessions) sans pouvoir y toucher.
        "amenagement.*.read",
 # Lecture transversale du reseau d'agences (comparatif, effectifs) -
 # coherent avec le mandat "lecture seule, aucune ecriture" de l'auditeur.
        "agences.*.read",
 # Lecture transverse des achats et du referentiel fournisseurs.
        "achats.*.read", "fournisseurs.*.read",
        "service_client.*.read",
 # Lecture transversale de la chaine supply chain (audit).
        "supply_chain.*.read",
 # Lecture transverse des domaines combles par l'audit 2025 :
 # reports/BI, dashboards, objectifs departements, communication.
        "reports.scheduled_report.read", "reports.report_template.read", "reports.data_export.read", "reports.ad_hoc_query.read", "reports.olap_cube.read",
        "dashboard.alert_rule.read", "dashboard.operational_kpi.read", "dashboard.refresh_job.read", "dashboard.saved_view.read", "dashboard.scorecard.read",
        "departments.*.read", "communication.*.read",
    ]),
    ("TRANSIT_PRINCIPAL", 2, "Transitaire principal : gestion et validation des dossiers", [
        "transit.*.*", "acconage.*.read", "magasin.stock.read", "fiscalite.declarations.read",
    ]),
    ("DECLARANT", 3, "Declarant en douane : preparation des declarations", [
        "transit.dossier.read", "transit.dossier.create", "transit.dossier.modify",
        "transit.declaration.read", "transit.declaration.create", "transit.declaration.modify",
        "acconage.manifeste.read",
    ],),
 # le magasinier execute tout le circuit magasin sans jamais
 # approuver (valider reception, traiter retour, approuver inventaire,
 # resoudre litige, exporter les KPI restent la competence du chef).
    ("MAGASINIER", 3, "Magasinier : execution complete des circuits magasin, sans validation", [
        "magasin.stock.read", "magasin.stock.create", "magasin.stock.modify",
        "magasin.article_catalog.read", "magasin.article_catalog.create", "magasin.article_catalog.modify",
        "magasin.mouvement.read", "magasin.mouvement.create", "magasin.mouvement.modify",
        "magasin.picking.read", "magasin.picking.create", "magasin.picking.modify",
 # Le magasinier voit les demandes de retrait (bloquees ou validees)
 # pour les executer ; la validation reste au customer service.
        "service_client.commandes.read",
 # Le magasinier voit les nantissements : la marchandise gelee ne
 # doit pas etre preparee pour un retrait client.
        "magasin.nantissement.read",
        "magasin.inventaire.read", "magasin.inventaire.create", "magasin.inventaire.modify",
        "achats.reception.read", "achats.reception.create", "achats.reception.modify",
    ]),
    ("CHEF_MAGASIN", 2, "Chef de magasin : pilotage et validation complete du depot", [
        "magasin.*.*",
 # Le chef de magasin pilote la chaine amont : commandes fournisseur
 # manuelles + lecture du pipeline/KPIs consolides.
        "supply_chain.commandes.*", "supply_chain.pilotage.read",
 # Le chef execute aussi les receptions et doit pouvoir les valider;
 # seul le declenchement de commande d'achat (reappro auto) reste
 # un acte d'achat qu'il porte, jamais le magasinier.
        "achats.reception.read", "achats.reception.create", "achats.reception.modify",
        "achats.reception.approve",
        "achats.commande.read", "achats.commande.create",
        "fournisseurs.referentiel.read",
        "service_client.commandes.read",
    ]),
 # Portail client B2B (routeur b2b_deep). Le responsable commercial pilote la
 # relation client en libre-service (reservations, contrats/tarifs, credit,
 # documents, reclamations, SLA, rapports de compte). Il lit la facturation
 # pour afficher factures et devis du client dans son portail, sans y toucher.
    ("RESPONSABLE_COMMERCIAL", 2, "Responsable commercial / customer service : pilotage du portail client B2B et des demandes de retrait", [
        "b2b.*.*", "facturation.*.read",
 # Customer service : le CS cause avec le client, verifie la solvabilite
 # et valide les retraits avant execution magasin (acces complet).
        "service_client.*.*",
 # Le customer service declare aussi les B/L par marchandise et le
 # navire du client (besoin metier : CS = moteur de la relation client).
        "acconage.connaissement.*", "acconage.navire.read", "acconage.navire.create", "acconage.navire.modify",
 # Le customer service orchestre la relation client : il pilote la
 # vue supply chain consolidee et les commandes fournisseur.
        "supply_chain.*.*",
 # Ces droits de lecture sont les references minimales necessaires pour
 # composer une commande fournisseur sans ouvrir la gestion du magasin.
        "fournisseurs.referentiel.read", "magasin.stock.read",
    ]),
    ("CHEF_PARC", 2, "Chef de parc : gestion complete de la flotte et du fret", [
        "parc.*.*",
 # Le chef de parc porte aussi l'exploitation du fret (routeur
 # transport_deep: tournees, convois, ADR, facturation fret,
 # checkpoints, penalites, assurance marchandise, sous-traitants,
 # registre/documentation vehicule, KPI). Il etend « transport.*.read »
 # qu'il detient deja en lecture.
        "transport.*.*",
 # Fret multi-modal (routeurs aerien/ferroviaire/fluvial/log3pl_deep): le
 # chef de parc etend sa responsabilite freight au-dela de la route (air,
 # fer, fleuve, logistique 3PL sous-traitee).
        "aerien.*.*", "ferroviaire.*.*", "fluvial.*.*", "log3pl.*.*",
 # pipeline, courier express, chaine du froid, heavy-lift.
        "pipeline.*.*", "courier.*.*", "coldchain.*.*", "heavylift.*.*",
 # Demandes de transport clients : le chef de parc planifie (lecture).
        "service_client.transport.read",
 # Le chef de parc suit la sortie de stock cote transport : lecture
 # du pipeline et des KPIs supply chain.
        "supply_chain.pilotage.read",
        "gps.tracking.read", "gps.alertes.modify",
        "admin.support_ticket.*", "transport.incident.*", "transport.vehicle_registry.*", "parc.fuel_consumption.*", "parc.documents.*", "b2b.client_onboarding.*", "b2b.contract_tracking.*"]),
    ("DISPATCHER", 3, "Dispatcher transport : missions et tournes", [
        "transport.mission.read", "transport.mission.create", "transport.dispatch.read",
        "transport.dispatch.create", "transport.dispatch.modify", "parc.flotte.read",
 # Le dispatcher lit les demandes de transport clients pour planifier.
        "service_client.transport.read",
 # ... et la position de la chaine amont (stock disponible) pour
 # planifier les enlèvements.
        "supply_chain.pilotage.read",
    ]),
    ("ADMIN_RH", 2, "Administrateur RH : gestion complete du personnel", [
        "rh.*.*", "paie.*.read", "paie.bulletin.create", "conges.*.*",
    ]),
    ("QHSE", 3, "Officier QHSE : conformite, incidents et pilotage du systeme", [
        "gouvernance.*.read", "transport.*.read", "parc.documents.read",
 # l'officier porte desormais tout le module qhse. Pas
 # d'action « approve » n'expose ici: declarer un accident ou mener
 # une investigation sont deja des actes completes, pas des brouillons
 # a valider par un tiers.
        "qhse.*.*",
    ]),
 # le circuit d'acconage (navire -> escale -> arrimage ->
 # manutention -> connaissements -> frais) est pilote par le chef
 # d'exploitation; l'operateur execute au quai sans jamais approuver
 # (valider le plan d'arrimage, cloturer les dockers, emettre un
 # connaissement ou contester un frais restent des actes du chef).
    ("CHEF_EXPLOITATION", 2, "Chef d'exploitation du terminal : pilotage complet de l'acconage et des operations de quai", [
        "acconage.*.*",
 # Le chef d'exploitation est le proprietaire metier des operations du
 # terminal (routeur port_deep: escale, soutage, pilotage, remorquage,
 # manutention, demurrage, gate pass, tally, parc, dechets navires).
        "port.*.*",
        "magasin.stock.read", "transport.*.read",
 # le chef n'est pas officier QHSE, mais c'est lui qui
 # declare les accidents du quai, demande un permis de travail,
 # consulte la segregation IMDG avant co-stivage et signale un risque.
        "qhse.accident.read", "qhse.accident.create", "qhse.accident.modify",
        "qhse.permis.create", "qhse.permis.read", "qhse.imdg.read", "qhse.risque.create",
 # Un chantier d'amenagement ferme un poste ou change la portance d'une
 # aire: le chef d'exploitation doit voir l'avancement et les arretes
 # domaniaux, sans les rediger.
        "amenagement.infrastructure.read", "amenagement.dragage.read",
        "amenagement.projet.read", "amenagement.titre_domanial.read",
 # Un poste ferme ou une aire changeee se refere a la place portuaire:
 # lecture du referentiel, jamais declaration d'une place.
        "amenagement.place.read",
 # le chef d'exploitation lit les OT maintenance des
 # equipements de quai (STS/RTG/PM/reefers) et la traçabilité
 # operationnelle des transferts cargo. Il ne saisit pas les OT
 # (tache du service maintenance) ni ne signe les horodatages.
        "maintindustrielle.*.read", "tracabilite.*.read",
    ]),
    ("OPERATEUR_ACCONAGE", 3, "Operateur d'acconage : execution au quai, sans validation", [
        "acconage.navire.read", "acconage.escale.read", "acconage.escale.create",
        "acconage.escale.modify",
        "acconage.stowage.create", "acconage.stowage.modify",
        "acconage.moyen.read", "acconage.reservation.create", "acconage.reservation.modify",
        "acconage.conteneur.create", "acconage.conteneur.modify",
        "acconage.manifeste.read", "acconage.manifeste.create", "acconage.manifeste.modify",
 # L'operateur lit les B/L par marchandise (l'acconage les consomme) mais
 # ne les emet JAMAIS : le connaissement est un titre juridique, sa
 # declaration releve du customer service / du chef d'exploitation.
        "acconage.connaissement.read",
        "acconage.packing_list.read", "acconage.packing_list.create",
        "acconage.frais.read", "acconage.frais.create",
        "acconage.nettoyage.create", "acconage.nettoyage.modify",
        "acconage.dockers.read", "acconage.dockers.create", "acconage.dockers.modify",
        "acconage.dockers.delete",
    ]),
 # Departement amenagement portuaire. Le chef de departement porte les
 # actes d'engagement (approbation d'un schema directeur, visa de maturite,
 # attribution d'un marche, delivrance d'un titre domanial); l'ingenieur
 # preparatoire instruit et tient l'inventaire sans jamais trancher.
    ("CHEF_AMENAGEMENT_PORTUAIRE", 2, "Chef du departement amenagement portuaire : pilotage complet du domaine et des operations", [
        "amenagement.*.*",
 # Le chef d'amenagement instruit les dossiers qui engagent la caisse
 # et doit donc lire la programmation finance; il n'approuve rien cote
 # comptable.
        "comptabilite.journal.read", "tresorerie.mouvement.read",
        "port.quai.read", "port.zone.read",
        "qhse.certification.read", "qhse.enregistrement.read",
    ]),
    ("INGENIEUR_AMENAGEMENT", 3, "Ingenieur genie portuaire : etudes, suivi des travaux et inventaire du domaine", [
        "amenagement.*.read",
 # Regle du role: il tient les neuf registres (saisie et correction), il
 # ne tranche rien. Les create/modify couvrent donc les NEUF sous-modules
 # -- concession comprise, le cahier des charges et la consistance des
 # biens reversibles etant des pieces techniques --, tandis que les
 # approve (actes d'engagement) et les delete restent du chef.
        "amenagement.schema_directeur.create", "amenagement.schema_directeur.modify",
        "amenagement.projet.create", "amenagement.projet.modify",
        "amenagement.programmation.create", "amenagement.programmation.modify",
        "amenagement.marche.create", "amenagement.marche.modify",
        "amenagement.titre_domanial.create", "amenagement.titre_domanial.modify",
        "amenagement.concession.create", "amenagement.concession.modify",
        "amenagement.infrastructure.create", "amenagement.infrastructure.modify",
        "amenagement.dragage.create", "amenagement.dragage.modify",
        "amenagement.autorisation.create", "amenagement.autorisation.modify",
 # Le referentiel des places n'est alimente par aucune autre route de
 # l'application: c'est l'ingenieur qui releve code, denomination,
 # autorite concessionnaire et tirant d'eau sur les documents officiels.
 # Il ne supprime jamais une place (table partagee): il la desactive.
        "amenagement.place.create", "amenagement.place.modify",
 # Un quai mis hors service pour travaux se coordonne avec l'exploitation:
 # lecture utile, pas decision.
        "port.quai.read",
    ]),
 # ---- maintenance industrielle ------------------------------------
    ("CHEF_MAINTENANCE", 2, "Chef maintenance : pilotage complet du cycle de vie des actifs industriels (FMEA, RCM, TPM)", [
 # Pilote les 25 registres de maintenance (actifs › composants › BOM ›
 # catalogue pièce › pièces sérialisées singleton › stock › mouvements ›
 # modes FMEA › plans préventifs/conditionnels/prédictifs › tâches ›
 # OT curatifs/évolutifs/correctifs › pannes › OT pièces/labour/outils ›
 # RCA › campagnes révision › graissage › conditions › capteurs ›
 # modèles prédictifs › KPI fiabilité MTBF/MTTR/OEE › inspections
 # réglementaires › budget › prestataires).
        "maintindustrielle.*.*",
 # Le chef lit la traçabilité (hash chain) pour auditer les OT, et les
 # actifs opérationnels côté terminal (quay_equipment) et magasin
 # (inventaire des pièces).
        "tracabilite.*.read",
        "port.quay_equipment.read", "magasin.stock.read",
    ]),
    ("TECHNICIEN_MAINTENANCE", 3, "Technicien maintenance : exécution des OT, saisie des consommations pièces/heures, sans validation budgétaire ni suppression", [
 # Le technicien clôture ses OT, consomme les pièces, relève les
 # capteurs et les conditions; il ne valide pas le budget, ne clôture
 # pas une campagne de grande révision, ne supprime jamais un actif
 # (désactivation via modify).
        "maintindustrielle.nomenclature.read",
        "maintindustrielle.assets.read", "maintindustrielle.components.read",
        "maintindustrielle.spare_parts.read", "maintindustrielle.bill_of_material.read",
        "maintindustrielle.serialized_parts.read", "maintindustrielle.serialized_parts.modify",
        "maintindustrielle.inventory.read", "maintindustrielle.movements.read",
        "maintindustrielle.movements.create",
        "maintindustrielle.failure_modes.read",
        "maintindustrielle.plans.read", "maintindustrielle.tasks.read",
        "maintindustrielle.tasks.create", "maintindustrielle.tasks.modify",
        "maintindustrielle.work_orders.read", "maintindustrielle.work_orders.create",
        "maintindustrielle.work_orders.modify",
        "maintindustrielle.asset_failures.read", "maintindustrielle.asset_failures.create",
        "maintindustrielle.asset_failures.modify",
        "maintindustrielle.wo_parts.read", "maintindustrielle.wo_parts.create",
        "maintindustrielle.wo_parts.modify",
        "maintindustrielle.wo_labours.read", "maintindustrielle.wo_labours.create",
        "maintindustrielle.wo_labours.modify",
        "maintindustrielle.wo_tools.read", "maintindustrielle.wo_tools.create",
        "maintindustrielle.wo_tools.modify",
        "maintindustrielle.root_causes.read", "maintindustrielle.root_causes.create",
        "maintindustrielle.root_causes.modify",
        "maintindustrielle.overhauls.read",
        "maintindustrielle.lubrication.read", "maintindustrielle.lubrication.create",
        "maintindustrielle.lubrication.modify",
        "maintindustrielle.condition_readings.read",
        "maintindustrielle.condition_readings.create",
        "maintindustrielle.condition_readings.modify",
        "maintindustrielle.sensors.read",
        "maintindustrielle.predictive_models.read",
        "maintindustrielle.reliability_kpis.read",
        "maintindustrielle.inspections.read", "maintindustrielle.inspections.create",
        "maintindustrielle.inspections.modify",
        "maintindustrielle.vendors.read",
 # Le technicien lit le stock magasin pour tirer ses pièces et la
 # géolocalisation pour retracer ses interventions.
        "magasin.stock.read", "magasin.mouvement.create", "tracabilite.geolocations.read",
    ]),
 # ---- traçabilité & sécurité -------------------------------------
    ("RESPONSABLE_TRACABILITE", 2, "Responsable traçabilité bout-en-bout : pilotage des chaînes de custody, horodatages qualifiés, sceaux ISO 17712 et conformité RGPD / loi Cameroun 2010/041", [
 # Le responsable possède l'ensemble des 19 registres traçabilité:
 # événements, chaîne de custody, généalogie lot/serial, empreintes,
 # géolocalisation, chaîne du froid, PC incident, exports réglementaires,
 # journal inaltérable, horodatage, signatures témoin, preuves Merkle,
 # sceaux, transferts cargo, logs d'accès, consentements, anti-
 # falsification, politiques de rétention.
        "tracabilite.*.*",
 # Il lit les opérations qui nourrissent la chaîne (BL, LSE, facture,
 # conteneur, magasin, transport) et les OT maintenance pour les
 # pièces changées en intervention.
        "transport.*.read", "magasin.*.read", "acconage.*.read",
        "port.*.read", "maintindustrielle.*.read",
    ]),
    ("RSSI", 3, "RSSI / Sécurité SI : surveillance des accès, détection anti-falsification, gestion des consentements", [
 # Le RSSI pilote la sécurité d'accès, l'anti-falsification et les
 # consentements. Les logs inaltérables sont en lecture seule (append-
 # only de par leur conception hash chain); il ne modifie jamais un
 # événement tracabilite brut ni un sceau.
        "tracabilite.nomenclature.read",
        "tracabilite.access_logs.read", "tracabilite.access_logs.create",
        "tracabilite.anti_tampering.read", "tracabilite.anti_tampering.create",
        "tracabilite.anti_tampering.modify",
        "tracabilite.consents.read", "tracabilite.consents.create",
        "tracabilite.consents.modify",
        "tracabilite.audit_logs.read", "tracabilite.document_hashes.read",
        "tracabilite.merkle_proofs.read", "tracabilite.merkle_proofs.create",
        "tracabilite.timestamps.read", "tracabilite.timestamps.create",
 # Il audite les logs de la console plateforme (super admin).
        "superadmin.platform_audit.read", "audit.journal.read",
    ]),
 # ---- roles transverses de l'organigramme port autonome -------------
    ("JURISTE", 3, "Juridique et contentieux : contrats, echeances et litiges OHADA", [
        "juridique.contrats.read", "juridique.contrats.create", "juridique.contrats.modify",
        "juridique.contentieux.read", "juridique.contentieux.create", "juridique.contentieux.modify",
        "juridique.echeances.read",
    ]),
    ("SECRETAIRE", 3, "Secretariat general : accueil, congés et echeances du cabinet", [
        "conges.demande.read", "conges.demande.create", "conges.demande.modify",
        "conges.pointage.read",
        "juridique.echeances.read",
    ]),
    ("CHAUFFEUR", 3, "Chauffeur : execution de ses missions et collecte des POD", [
        "transport.mission.read",
        "transport.epod.read", "transport.epod.create", "transport.epod.modify",
        "transport.vehicle_document.read",
        "gps.tracking.read",
    ]),
 # ---- intervenants terrain & support (organigramme complet) ----------
    ("GARDIEN", 3, "Gardien de la guérite : controle des gate passes et surveillance du parc a quai", [
        "port.gate_pass.read", "port.gate_pass.create", "port.gate_pass.modify",
        "port.yard.read", "port.pesee.read",
        "acconage.navire.read", "acconage.escale.read",
    ]),
    ("AGENT_ENTRETIEN", 3, "Agent d'entretien et propreté : nettoyage des zones et gestion des dechets", [
        "acconage.nettoyage.create", "acconage.nettoyage.modify",
        "qhse.waste_management.read",
        "port.yard.read", "port.zone.read",
    ]),
    ("SUPPORT_IT", 3, "Support informatique : supervision des acces, journaux et parametres communs", [
        "tracabilite.access_logs.read", "tracabilite.audit_logs.read",
        "audit.journal.read",
        "users.comptes.read", "users.statuts.read",
        "settings.communs.read",
    ]),
    ("MANUTENTIONNAIRE", 3, "Manutentionnaire : execution au quai (arrimage, tally, dockers)", [
        "acconage.navire.read", "acconage.escale.read", "acconage.moyen.read",
        "acconage.conteneur.create", "acconage.conteneur.modify",
        "acconage.dockers.read", "acconage.dockers.create", "acconage.dockers.modify",
        "port.tally.read", "port.tally.create",
        "port.stevedoring_crew.read",
    ]),
    ("OPERATEUR_CHARIOT", 3, "Operateur de fenwick/chariot elevateur : deplacement des conteneurs en parc", [
        "acconage.moyen.read",
        "acconage.conteneur.create", "acconage.conteneur.modify",
        "acconage.escale.read",
        "port.yard.read", "port.gate_pass.read",
    ]),
]

# Roles de niveau 0/1: bypass automatique dans le moteur, pas de seed granulaire
# (SUPER_ADMIN / ADMIN_ENTREPRISE / CHEF_DEPARTEMENT / USER_STANDARD).


def iter_permission_rows():
    """Yield (code, domaine, module, sub_module, action) pour tout le catalogue."""
    seen = set()
    for domaine, ddata in DOMAINS.items():
        for module, mdata in ddata["modules"].items():
            for sub, actions in mdata["sub_modules"].items():
                for action in actions:
                    code = f"{module}.{sub}.{action}"
                    if code in seen:
                        continue
                    seen.add(code)
                    yield code, domaine, module, sub, action


def build_catalog_tree() -> List[Dict]:
    """Arborescence domaine > module > sous-module > actions pour l'UI."""
    tree = []
    for dom_key, ddata in DOMAINS.items():
        modules = []
        for mod_key, mdata in ddata["modules"].items():
            subs = [
                {"key": sub_key, "actions": actions}
                for sub_key, actions in mdata["sub_modules"].items()
            ]
            modules.append({"key": mod_key, "label": mdata["label"], "subModules": subs})
        tree.append({"key": dom_key, "label": ddata["label"], "modules": modules})
    return tree
