"""132 Delegations / suppleance.

Table ``delegations`` : une delegation active autorise le suppléant a
exercer les permissions granulaires du titulaire pendant la periode
(repli dans ``require_perm``, voir app/services/delegation_service.py).
"""
from alembic import op
import sqlalchemy as sa

revision = "132_delegations"
down_revision = "131_rbac_admin_superadmin_codes"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "delegations" in tables:
        return
    op.create_table(
        "delegations",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(),
                  sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("titulaire_id", sa.Integer(),
                  sa.ForeignKey("users.id"), nullable=False),
        sa.Column("suppleant_id", sa.Integer(),
                  sa.ForeignKey("users.id"), nullable=False),
        sa.Column("date_debut", sa.Date(), nullable=False),
        sa.Column("date_fin", sa.Date(), nullable=False),
        sa.Column("motif", sa.Text(), nullable=True),
        sa.Column("actif", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_by", sa.Integer(),
                  sa.ForeignKey("users.id"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_delegations_company_id", "delegations", ["company_id"])
    op.create_index("ix_delegations_titulaire_id", "delegations", ["titulaire_id"])
    op.create_index("ix_delegations_suppleant_id", "delegations", ["suppleant_id"])


def downgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "delegations" in tables:
        op.drop_table("delegations")
