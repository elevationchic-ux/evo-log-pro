"""126 : company_id vague 4 — perimetre tenant generalise.

267 tables metier depourvues de company_id scopees (audit tenant).
85 backfillees par jointure FK (users/tiers/missions/vehicules/
agencies/...), le reste reste NULL -> invisible tenants (secure par
defaut) ou attribue a l'unique entreprise en mono-tenant.

Idempotente (_has_column, UPDATE sur company_id NULL uniquement).
"""
from alembic import op
import sqlalchemy as sa

revision = "126_company_id_generalise"
down_revision = "125_company_id_rh"
branch_labels = None
depends_on = None

JOINS = [
    ("stowage_plans", "valide_par", "users", "company_id"),
    ("grues", "operator_id", "users", "company_id"),
    ("remorqueurs", "capitaine_id", "users", "company_id"),
    ("conteneurs", "agency_id", "agencies", "company_id"),
    ("manifestes", "controle_par", "users", "company_id"),
    ("nettoyage_cales", "inspection_par", "users", "company_id"),
    ("operations_acconage", "created_by", "users", "company_id"),
    ("dockers_temporaires", "created_by", "users", "company_id"),
    ("offres", "fournisseur_id", "tiers", "company_id"),
    ("lignes_comparatif", "fournisseur_id", "tiers", "company_id"),
    ("contrats_cadre", "fournisseur_id", "tiers", "company_id"),
    ("receptions", "fournisseur_id", "tiers", "company_id"),
    ("litiges_fournisseur", "fournisseur_id", "tiers", "company_id"),
    ("evaluations_fournisseur", "fournisseur_id", "tiers", "company_id"),
    ("crm_opportunities", "created_by", "users", "company_id"),
    ("freight_offers", "published_by", "users", "company_id"),
    ("tenant_api_keys", "created_by", "users", "company_id"),
    ("scheduled_reports", "cree_par", "users", "company_id"),
    ("ai_chat_messages", "user_id", "users", "company_id"),
    ("ai_feedback", "utilisateur_id", "users", "company_id"),
    ("lot_serial_tracks", "enregistre_par", "users", "company_id"),
    ("blockchain_ledger", "mined_by", "users", "company_id"),
    ("privacy_breaches", "enregistre_par", "users", "company_id"),
    ("chat_room_members", "user_id", "users", "company_id"),
    ("dossiers", "proprietaire_id", "users", "company_id"),
    ("versions_document", "document_id", "documents", "company_id"),
    ("signatures_document", "signataire_id", "users", "company_id"),
    ("workflows_document", "initiateur_id", "users", "company_id"),
    ("sceaux_numeriques", "createur_id", "users", "company_id"),
    ("analyses_ocr", "document_id", "documents", "company_id"),
    ("archivages_legal", "document_id", "documents", "company_id"),
    ("templates_document", "proprietaire_id", "users", "company_id"),
    ("partages_document", "partage_par", "users", "company_id"),
    ("historique_document", "utilisateur_id", "users", "company_id"),
    ("ecritures_comptables_ohada", "tiers_id", "tiers", "company_id"),
    ("factures_ohada", "client_id", "tiers", "company_id"),
    ("patentes", "entreprise_id", "tiers", "company_id"),
    ("paiements_locaux", "declarant_id", "users", "company_id"),
    ("tentatives_quiz", "utilisateur_id", "users", "company_id"),
    ("certifications_utilisateurs", "utilisateur_id", "users", "company_id"),
    ("support_utilisateurs", "utilisateur_id", "users", "company_id"),
    ("integrations_banque", "banque_id", "tiers", "company_id"),
    ("integrations_assureur", "assureur_id", "tiers", "company_id"),
    ("integrations_transitaire", "transitaire_id", "tiers", "company_id"),
    ("transferts_stock", "responsable_source", "users", "company_id"),
    ("inventaires_tournants", "responsable", "users", "company_id"),
    ("lignes_inventaire", "operateur", "users", "company_id"),
    ("fournisseurs_stock", "evaluateur", "users", "company_id"),
    ("commandes_fournisseur", "createur", "users", "company_id"),
    ("bons_sortie", "operateur", "users", "company_id"),
    ("retours_client", "operateur", "users", "company_id"),
    ("litiges_transporteur", "mission_id", "missions", "company_id"),
    ("colis", "operateur", "users", "company_id"),
    ("comptes_rendus_manutention", "controle_par", "users", "company_id"),
    ("ordres_maintenance", "technicien_id", "users", "company_id"),
    ("historique_maintenance", "utilisateur_id", "users", "company_id"),
    ("preferences_notification", "utilisateur_id", "users", "company_id"),
    ("lectures_notification", "utilisateur_id", "users", "company_id"),
    ("historique_envoi", "notification_id", "notifications", "company_id"),
    ("email_notifications", "notification_id", "notifications", "company_id"),
    ("sms_notifications", "notification_id", "notifications", "company_id"),
    ("whatsapp_notifications", "notification_id", "notifications", "company_id"),
    ("push_notifications", "notification_id", "notifications", "company_id"),
    ("accidents_travail", "employe_id", "users", "company_id"),
    ("signatures_permis_travail", "signataire_id", "users", "company_id"),
    ("dashboards_executifs", "proprietaire_id", "users", "company_id"),
    ("rapports", "cree_par", "users", "company_id"),
    ("historique_generation", "utilisateur_id", "users", "company_id"),
    ("exports", "utilisateur_id", "users", "company_id"),
    ("schedule_reports", "cree_par", "users", "company_id"),
    ("fournisseurs", "id", "tiers", "company_id"),
    ("partenaires", "id", "tiers", "company_id"),
    ("bureaux_douane", "port_id", "agencies", "company_id"),
    ("dossiers_transit_avance", "client_id", "tiers", "company_id"),
    ("visites_physiques", "inspecteur_id", "users", "company_id"),
    ("valorisations_douanieres", "valide_par", "users", "company_id"),
    ("incidents_corridor", "vehicule_id", "camions", "company_id"),
    ("trajets", "mission_id", "missions", "company_id"),
    ("temps_conduite", "validateur", "users", "company_id"),
    ("missions_sous_traitant", "client_id", "clients", "company_id"),
    ("accidents_transport", "vehicule_id", "vehicules", "company_id"),
    ("contraintes_dispatch", "dispatch_id", "dispatches", "company_id"),
    ("documents_pod", "upload_par", "users", "company_id"),
    ("kpi_performance", "conducteur_id", "conducteurs", "company_id"),
    ("alertes_performance", "resolue_par", "users", "company_id"),
]
TABLES = ["stowage_plans","positions_conteneur","grues","reservations_grue","remorqueurs","amarages","conteneurs","connaissements","packing_lists","manifestes","marchandises_dangereuses","surestaries","thc","nettoyage_cales","operations_acconage","dockers_temporaires","appels_offres","cahiers_charges","lignes_cdc","offres","lignes_offre","evaluations_offre","comparatifs","lignes_comparatif","contrats_cadre","lignes_bc","receptions","lignes_reception","litiges_fournisseur","historique_litige","evaluations_fournisseur","crm_opportunities","logistics_projects","fixed_assets","freight_offers","tenant_api_keys","scheduled_reports","e_invoice_signatures","ai_chat_messages","ai_feedback","lot_serial_tracks","temperature_readings","consignations","blockchain_ledger","privacy_breaches","security_escalation_settings","schemas_directeurs_amgt","projets_amenagement","documents_programmation_amgt","marches_amenagement","autorisations_domaniales_amgt","concessions_amenagement","infrastructures_amenagees","campagnes_dragage","autorisations_travaux_amgt","chat_room_members","dommages_conteneur_cycle","empotage_depotage_cycle","inspections_conteneur_cycle","dossiers","versions_document","signatures_document","workflows_document","sceaux_numeriques","analyses_ocr","archivages_legal","templates_document","partages_document","historique_document","articles_code_douanes","taux_reference_beac","bsc","csc","ape","dum","bv","lignes_facture_simple","plan_comptable_ohada","ecritures_comptables_ohada","exercices_comptables","factures_ohada","lignes_facture_ohada","tva_declarables","is_declarables","centimes_additionnels","patentes","bilans","comptes_resultat","signatures_electroniques","journaux_auxiliaires","lignes_journal","lettrages","ecritures_lettrees","grand_livre_lignes","balances_verification","lignes_balance","bilans_ohada_detailles","comptes_resultat_ohada_detailles","tafire","tft","sig","liasses_fiscales","notes_annexes","annexes_ohada","impots_cameroun","paiements_locaux","modules_formation","quizzes_formation","questions_quiz","tentatives_quiz","certifications_utilisateurs","support_utilisateurs","integrations","requetes_integration","webhooks_integration","sydonia_plus","guichet_unique","pcs","integrations_banque","integrations_assureur","integrations_transitaire","synchronisations","peremptions","reservations_stock","kits_articles","composants_kits","emplacements_detail","transferts_stock","inventaires_tournants","lignes_inventaire","fournisseurs_stock","commandes_fournisseur","lignes_commande_fournisseur","lignes_bon_reception","bons_sortie","lignes_bons_sortie","retours_client","litiges_transporteur","colis","entrepots_douane","declarations_entrepot","lignes_entrepot","fiches_magasin","mouvements_fiche","inventaires_douaniers","lignes_inventaire_douanier","surveillance_magazin","mises_consommation","reexportations","destructions","entretiens_stock","assurances_stock","comptes_rendus_manutention","ordres_maintenance","equipements_gmao","plans_maintenance","pieces_rechange_gmao","pieces_utilisees","calibrations","performance_equipement","historique_maintenance","electronic_pods","fuel_tank_sensors","procurement_purchase_orders","compliance_audits","templates_notification","preferences_notification","lectures_notification","campagnes_notification","historique_envoi","email_notifications","sms_notifications","whatsapp_notifications","push_notifications","organizations","outbox_events","equipements","ports_cameroun","terminaux_portuaires","tarifs_portuaires","equipements_portuaires","zones_portuaires","analyses_risques","actions_prevention","plans_prevention","epi_requis","accidents_travail","investigations_accidents","normes_certifications","audits_qualite","haccp_plans","points_critiques_ccp","enregistrements_haccp","formations_qhse","indicateurs_qhse","signatures_permis_travail","reglementations","alertes_reglementaires","documents_utilisateur","procedures_operationnelles","faqs","dashboards_executifs","kpis","rapports","historique_generation","exports","widgets","drill_downs","schedule_reports","tableaux_bord_operationnels","indicateurs_financiers","indicateurs_douaniers","competences","offres_emploi","candidatures","companies","subscription_plans","fournisseurs","partenaires","declarations_douanieres","bureaux_douane","dossiers_transit_avance","visites_physiques","valorisations_douanieres","nomenclature_cemac","declarations_douaniere_avance","lignes_declaration","bons_ad","amc","credits_enlevement","droits_port","timbres_usage","litiges_douaniers","archivage_dossiers","procedures_urgent","corridors_cemac_transit","postes_frontaliers","procedures_tir","procedures_tsd","frais_corridor","scelles_routiers_transit","incidents_corridor","trajets","temps_conduite","sous_traitants","contrats_sous_traitants","missions_sous_traitant","accidents_transport","contraintes_dispatch","documents_pod","kpi_performance","tableaux_bord_transport","alertes_performance","zones_geofencing","carnets_tir","cmrs","scelles_routiers","positions_transport","cet_suivi","assurances_fap","planning_livraison","preuves_livraison","incidents_transport","controles_routiers","taxes_routieres","corridors_cemac","permissions"]


def _has_column(table, col):
    try:
        return col in [c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)]
    except Exception:
        return False


def upgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    for t in TABLES:
        if t in tables and not _has_column(t, "company_id"):
            op.add_column(t, sa.Column("company_id", sa.Integer(), nullable=True))
            op.create_index(f"ix_{t}_company_id", t, ["company_id"])
    for t, fk, parent, pcol in JOINS:
        if t in tables and parent in tables and fk and _has_column(parent, pcol):
            try:
                bind.execute(sa.text(
                    f"UPDATE {t} SET company_id = ("
                    f"  SELECT p.{pcol} FROM {parent} p WHERE p.id = {t}.{fk}"
                    f") WHERE company_id IS NULL AND {fk} IS NOT NULL"))
            except Exception:
                pass
    n = bind.execute(sa.text("SELECT COUNT(*) FROM companies")).scalar() or 0
    if n == 1:
        cid = bind.execute(sa.text("SELECT id FROM companies LIMIT 1")).scalar()
        for t in TABLES:
            if t in tables:
                try:
                    bind.execute(sa.text(
                        f"UPDATE {t} SET company_id = :cid WHERE company_id IS NULL"
                    ), {"cid": cid})
                except Exception:
                    pass


def downgrade():
    for t in TABLES:
        bind = op.get_bind()
        if t in set(sa.inspect(bind).get_table_names()) and _has_column(t, "company_id"):
            try: op.drop_index(f"ix_{t}_company_id", table_name=t)
            except Exception: pass
            try: op.drop_column(t, "company_id")
            except Exception: pass
