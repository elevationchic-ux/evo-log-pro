"""123 : company_id sur les tables metier sans isolation tenant.

Audit tenant : ~200 classes metier n'ont pas de company_id, donc
tenant_enforcement ne les filtre pas -> fuite inter-entreprises.
Cette migration couvre le sous-ensemble a lien utilisateur direct
(backfill fiable) :

- audit_logs          (user_id -> users.company_id)
- frais_missions      (user_id)
- avances_missions    (user_id)
- notifications       (destinataire_id -> users.company_id)
- tours               (createur -> users.company_id)

Backfill : jointure sur users.company_id ; a defaut, si la base ne
contient QU'UNE entreprise, toutes les lignes restantes lui sont
attribuees (deploiement mono-tenant). Les lignes non rattachees
restent NULL -> invisibles pour les tenants (secure par defaut,
le filtre est company_id = :cid strict).

Les ~190 autres entites (transport_avance livraisons/pods, rh conges,
douane, documents, reporting...) restent a traiter : chantier
documente dans AGENTS.md.

Idempotente : _has_column + UPDATE cibles uniquement company_id NULL.
"""
from alembic import op
import sqlalchemy as sa

revision = "123_company_id_tables_sensibles"
down_revision = "122_rbac_domains_reports_dashboard"
branch_labels = None
depends_on = None

TABLES = [
    ("audit_logs", "user_id"),
    ("frais_missions", "user_id"),
    ("avances_missions", "user_id"),
    ("notifications", "destinataire_id"),
    ("tours", "createur"),
]


def _has_column(table, col):
    bind = op.get_bind()
    cols = [c["name"] for c in sa.inspect(bind).get_columns(table)]
    return col in cols


def upgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    for table, _fk in TABLES:
        if table not in tables:
            continue
        if not _has_column(table, "company_id"):
            op.add_column(table, sa.Column("company_id", sa.Integer(), nullable=True))
            op.create_index(f"ix_{table}_company_id", table, ["company_id"])

    # Backfill via la FK utilisateur
    for table, fk in TABLES:
        if table not in tables:
            continue
        bind.execute(sa.text(
            f"UPDATE {table} SET company_id = ("
            f"  SELECT u.company_id FROM users u WHERE u.id = {table}.{fk}"
            f") WHERE company_id IS NULL AND {fk} IS NOT NULL"
        ))

    # Fallback mono-entreprise : une seule company -> tout lui revient
    n = bind.execute(sa.text("SELECT COUNT(*) FROM companies")).scalar() or 0
    if n == 1:
        cid = bind.execute(sa.text("SELECT id FROM companies LIMIT 1")).scalar()
        for table, _fk in TABLES:
            if table in tables:
                bind.execute(sa.text(
                    f"UPDATE {table} SET company_id = :cid WHERE company_id IS NULL"
                ), {"cid": cid})


def downgrade():
    for table, _fk in TABLES:
        bind = op.get_bind()
        if table in set(sa.inspect(bind).get_table_names()) and _has_column(table, "company_id"):
            try:
                op.drop_index(f"ix_{table}_company_id", table_name=table)
            except Exception:
                pass
            try:
                op.drop_column(table, "company_id")
            except Exception:
                pass  # best-effort, convention migrations 014/118
