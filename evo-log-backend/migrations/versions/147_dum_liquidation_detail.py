"""Persist the customs engine's DUM tax breakdown and rate provenance."""
from alembic import op
import sqlalchemy as sa


revision = "147_dum_liquidation_detail"
down_revision = "146_bl_article_client_links"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "dum" not in tables:
        return
    columns = {row["name"] for row in sa.inspect(bind).get_columns("dum")}
    if "liquidation_json" not in columns:
        op.add_column("dum", sa.Column("liquidation_json", sa.JSON(), nullable=True))


def downgrade():
    pass
