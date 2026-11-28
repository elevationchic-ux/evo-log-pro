"""127 : retrait company_id des tables plateforme/catalogue.

La vague 4 (126) a scope par erreur des tables d'infrastructure :
- companies.company_id            (auto-reference sans objet)
- subscription_plans.company_id   (plans = catalogue global ; cree
  une 2e voie FK Company<->SubscriptionPlan -> mapper ambigue,
  crash boucle outbox)
- organizations.company_id        (l'organisation EST le tenant)
- permissions.company_id          (catalogue RBAC global ; les
  permissions semees ont company_id NULL -> invisibles tenants,
  casse les grants)

Colonnes retirees des modeles ; drop best-effort (SQLite refuse
DROP COLUMN sur colonne porteuse de REFERENCES — convention 014/118).
"""
from alembic import op
import sqlalchemy as sa

revision = "127_retrait_company_id_plateforme"
down_revision = "126_company_id_generalise"
branch_labels = None
depends_on = None

TARGETS = [("companies","company_id"),("subscription_plans","company_id"),
           ("organizations","company_id"),("permissions","company_id")]


def _has_column(table,col):
    try:
        return col in [c["name"] for c in sa.inspect(op.get_bind()).get_columns(table)]
    except Exception:
        return False


def upgrade():
    for t,c in TARGETS:
        if _has_column(t,c):
            try:
                op.drop_index(f"ix_{t}_company_id", table_name=t)
            except Exception: pass
            try:
                op.drop_column(t,c)
            except Exception: pass  # best-effort


def downgrade():
    for t,c in TARGETS:
        if not _has_column(t,c):
            try:
                op.add_column(t, sa.Column(c, sa.Integer(), nullable=True))
            except Exception: pass
