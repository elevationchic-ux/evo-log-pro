"""drop_tables_orphelines

Suppression des 16 tables SQLite orphelines : presentes en base mais sans
modele ORM correspondant (ni dans Base.metadata ni dans aucun fichier
app/models). Ce sont des restes de schemas legacy (tournees,
lignes_factures, maintenance_preventive, incidents, procedures_securite,
rapports_qhse, pieces_rechange, kits/composants, operations conteneurs
cycle_conteneur/dommages/emotage/inspections, contrats_sous_traitant,
lignes_bon_sortie, interventions) — aucun router ni service ne les lit.

Les 5 tables de app/models/reglementaire.py (reglementations,
alertes_reglementaires, documents_utilisateur, procedures_operationnelles,
faqs) sont conservees : module service actif et couvert par tests.

Idempotent : DROP TABLE IF EXISTS equivalents via inspection prealable.
Downgrade = no-op (tables legacy sans modele ; les donnees etaient de test).

Revision ID: 128_drop_tables_orphelines
Revises: 127_retrait_company_id_plateforme
"""
from alembic import op
import sqlalchemy as sa


revision = "128_drop_tables_orphelines"
down_revision = "127_retrait_company_id_plateforme"
branch_labels = None
depends_on = None

TABLES = [
    "composants_kit",
    "contrats_sous_traitant",
    "cycle_conteneur",
    "dommages_conteneur",
    "empotage_depotage",
    "incidents",
    "inspections_conteneur",
    "interventions",
    "kits_article",
    "lignes_bon_sortie",
    "lignes_factures",
    "maintenance_preventive",
    "pieces_rechange",
    "procedures_securite",
    "rapports_qhse",
    "tournees",
]


def _existing_tables(bind):
    insp = sa.inspect(bind)
    return set(insp.get_table_names())


def upgrade() -> None:
    bind = op.get_bind()
    existing = _existing_tables(bind)
    for name in TABLES:
        if name in existing:
            op.drop_table(name)


def downgrade() -> None:
    # no-op : tables legacy sans modele ORM, contenu = donnees de test
    pass
