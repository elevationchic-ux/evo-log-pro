"""Lier les BL et declarations DUM aux clients et articles reels.

Revision ID: 146_bl_article_client_links
"""
from alembic import op
import sqlalchemy as sa

revision = "146_bl_article_client_links"
down_revision = "145_supply_chain_approval_read"
branch_labels = None
depends_on = None


def _add_column_if_missing(table, name, column):
    bind = op.get_bind()
    columns = {row["name"] for row in sa.inspect(bind).get_columns(table)}
    if name not in columns:
        op.add_column(table, column)


def upgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if "bsc" in tables:
        _add_column_if_missing("bsc", "client_id", sa.Column("client_id", sa.Integer(), nullable=True))
        _add_column_if_missing("bsc", "article_id", sa.Column("article_id", sa.Integer(), nullable=True))
        _add_column_if_missing("bsc", "poids_net_tonnes", sa.Column("poids_net_tonnes", sa.Numeric(), nullable=True))
        _add_column_if_missing("bsc", "nombre_colis", sa.Column("nombre_colis", sa.Integer(), nullable=True))
        _add_column_if_missing("bsc", "marchandise", sa.Column("marchandise", sa.Text(), nullable=True))
        _add_column_if_missing("bsc", "nomenclature", sa.Column("nomenclature", sa.String(length=20), nullable=True))
        _add_column_if_missing("bsc", "marchandises_json", sa.Column("marchandises_json", sa.JSON(), nullable=True))

    if "dum" in tables:
        _add_column_if_missing("dum", "numero_connaisse", sa.Column("numero_connaisse", sa.String(length=50), nullable=True))
        _add_column_if_missing("dum", "client_id", sa.Column("client_id", sa.Integer(), nullable=True))
        _add_column_if_missing("dum", "article_id", sa.Column("article_id", sa.Integer(), nullable=True))
        _add_column_if_missing("dum", "marchandises_json", sa.Column("marchandises_json", sa.JSON(), nullable=True))


def downgrade():
    pass
