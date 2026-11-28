"""124 : company_id vague 2 — chaine transport_avance + documents.

Backfills par jointures sur tables deja scopees (ordre compte :
parents avant enfants) :

- livraisons        <- tours.company_id        (tournee_id)
- pods              <- livraisons.company_id   (livraison_id)
- dispatches        <- missions.company_id     (mission_id)
- arrets            <- dispatches.company_id   (dispatch_id)
- frais_kilometriques <- missions.company_id   (mission_id)
- positions_gps     <- vehicules.company_id    (vehicule_id)
- evenements_vehicule <- vehicules.company_id  (vehicule_id)
- maintenances_preventives <- vehicules.company_id (vehicule_id)
- documents         <- users.company_id        (proprietaire_id)

Fallback mono-entreprise identique a 123. Lignes non rattachees :
NULL -> invisibles tenants (secure par defaut).

Idempotente (_has_column + UPDATE sur company_id NULL uniquement).
"""
from alembic import op
import sqlalchemy as sa

revision = "124_company_id_transport_docs"
down_revision = "123_company_id_tables_sensibles"
branch_labels = None
depends_on = None

# (table, colonne_fk, table_parente, colonne_cible)
JOINS = [
    ("livraisons", "tournee_id", "tours", "company_id"),
    ("pods", "livraison_id", "livraisons", "company_id"),
    ("dispatches", "mission_id", "missions", "company_id"),
    ("arrets", "dispatch_id", "dispatches", "company_id"),
    ("frais_kilometriques", "mission_id", "missions", "company_id"),
    ("positions_gps", "vehicule_id", "vehicules", "company_id"),
    ("evenements_vehicule", "vehicule_id", "vehicules", "company_id"),
    ("maintenances_preventives", "vehicule_id", "vehicules", "company_id"),
    ("documents", "proprietaire_id", "users", "company_id"),
]
TABLES = [j[0] for j in JOINS]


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
        if t in tables and parent in tables and _has_column(parent, pcol):
            bind.execute(sa.text(
                f"UPDATE {t} SET company_id = ("
                f"  SELECT p.{pcol} FROM {parent} p WHERE p.id = {t}.{fk}"
                f") WHERE company_id IS NULL AND {fk} IS NOT NULL"
            ))

    n = bind.execute(sa.text("SELECT COUNT(*) FROM companies")).scalar() or 0
    if n == 1:
        cid = bind.execute(sa.text("SELECT id FROM companies LIMIT 1")).scalar()
        for t in TABLES:
            if t in tables:
                bind.execute(sa.text(
                    f"UPDATE {t} SET company_id = :cid WHERE company_id IS NULL"
                ), {"cid": cid})


def downgrade():
    for t in TABLES:
        bind = op.get_bind()
        if t in set(sa.inspect(bind).get_table_names()) and _has_column(t, "company_id"):
            try: op.drop_index(f"ix_{t}_company_id", table_name=t)
            except Exception: pass
            try: op.drop_column(t, "company_id")
            except Exception: pass
