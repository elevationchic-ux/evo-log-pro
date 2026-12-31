"""Association explicite entre articles du referentiel et clients.

Revision ID: 148_article_client_associations
"""
from alembic import op
import sqlalchemy as sa

revision = "148_article_client_associations"
down_revision = "147_dum_liquidation_detail"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "article_clients" in tables:
        return
    op.create_table(
        "article_clients",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("company_id", sa.Integer(), nullable=True),
        sa.Column("article_id", sa.Integer(), nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=True, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.UniqueConstraint(
            "company_id", "article_id", "client_id",
            name="uix_article_client_company",
        ),
    )
    op.create_index(
        "ix_article_clients_company_id",
        "article_clients",
        ["company_id"],
        unique=False,
    )
    op.create_index(
        "ix_article_clients_article_id",
        "article_clients",
        ["article_id"],
        unique=False,
    )
    op.create_index(
        "ix_article_clients_client_id",
        "article_clients",
        ["client_id"],
        unique=False,
    )


def downgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "article_clients" in tables:
        op.drop_table("article_clients")
