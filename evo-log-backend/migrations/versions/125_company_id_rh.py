"""125 : company_id vague 3 — tables RH + formations.

Backfill employe_id -> users.company_id (12 tables) ;
formations <- agencies.company_id (agency_id).
Fallback mono-entreprise identique a 123/124.
Idempotente.
"""
from alembic import op
import sqlalchemy as sa

revision = "125_company_id_rh"
down_revision = "124_company_id_transport_docs"
branch_labels = None
depends_on = None

EMPLOYE_TABLES = ["conges","absences","temps_travail","participations_formation",
 "evaluations_performance","contrats_travail","salaires","primes",
 "documents_employe","organigramme","competences_employe"]
JOINS = EMPLOYE_TABLES + ["formations"]
TABLES = JOINS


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
    for t in EMPLOYE_TABLES:
        if t in tables and _has_column("users", "company_id"):
            bind.execute(sa.text(
                f"UPDATE {t} SET company_id = ("
                f"  SELECT u.company_id FROM users u WHERE u.id = {t}.employe_id"
                f") WHERE company_id IS NULL AND employe_id IS NOT NULL"))
    if "formations" in tables and "agencies" in tables and _has_column("agencies","company_id"):
        bind.execute(sa.text(
            "UPDATE formations SET company_id = ("
            "  SELECT a.company_id FROM agencies a WHERE a.id = formations.agency_id"
            ") WHERE company_id IS NULL AND agency_id IS NOT NULL"))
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
