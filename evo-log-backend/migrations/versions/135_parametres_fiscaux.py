"""135 Paramètres fiscaux configurables par tenant.

Table ``parametres_fiscaux`` : surcharge par company_id (NULL = défaut
global) des barèmes officiels CNPS/IRPP/TVA/douane/IS définis dans
``app/services/parametre_fiscal_service.py``.
"""
from alembic import op
import sqlalchemy as sa

revision = "135_parametres_fiscaux"
down_revision = "134_rbac_catalog_materialisation"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "parametres_fiscaux" in set(insp.get_table_names()):
        return
    op.create_table(
        "parametres_fiscaux",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=True),
        sa.Column("cle", sa.String(100), nullable=False),
        sa.Column("valeur", sa.Text, nullable=False),
        sa.Column("libelle", sa.String(255), nullable=True),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("mis_a_jour_par", sa.String(100), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), onupdate=sa.func.now()),
    )
    op.create_index("ix_parametres_fiscaux_company_id", "parametres_fiscaux", ["company_id"])
    op.create_index("ix_parametres_fiscaux_cle", "parametres_fiscaux", ["cle"])


def downgrade():
    op.drop_table("parametres_fiscaux")
