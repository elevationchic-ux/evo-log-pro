"""133 Extension agence : agency_id sur les tables metier magasin/transport.

Ajoute la colonne ``agency_id`` (nullable, indexee, FK agencies.id) aux
tables transactionnelles magasin et transport prioritaires. Le moteur
``agency_enforcement`` filtre automatiquement toute entite mappee possedant
la colonne : les lignes existantes gardent ``NULL`` = partagees entre
toutes les agences (rien ne disparait), les nouvelles ecritures sont
estampillees avec l'agence active de l'utilisateur.

Tables : stocks, mouvements_stocks, stock_alerts, stock_returns,
stock_valuations, consignment_stocks, magasinb_goods_receipts,
magasinb_stock_counts, transportb_dispatches, transportb_pods,
transport_atelages, transport_pannes, parc_mouvements, frais_missions,
avances_missions.
"""
from alembic import op
import sqlalchemy as sa

revision = "133_agency_id_magasin_transport"
down_revision = "132_delegations"
branch_labels = None
depends_on = None

TABLES = [
    "stocks", "mouvements_stocks", "stock_alerts", "stock_returns",
    "stock_valuations", "consignment_stocks",
    "magasinb_goods_receipts", "magasinb_stock_counts",
    "transportb_dispatches", "transportb_pods",
    "transport_atelages", "transport_pannes",
    "parc_mouvements", "frais_missions", "avances_missions",
]


def _columns(table):
    insp = sa.inspect(op.get_bind())
    if table not in set(insp.get_table_names()):
        return set()
    return {c["name"] for c in insp.get_columns(table)}


def _has_index(table, name):
    insp = sa.inspect(op.get_bind())
    return any(ix["name"] == name for ix in insp.get_indexes(table))


def upgrade():
    for table in TABLES:
        cols = _columns(table)
        if not cols:
            continue
        if "agency_id" not in cols:
            with op.batch_alter_table(table) as batch:
                batch.add_column(sa.Column(
                    "agency_id", sa.Integer(),
                    sa.ForeignKey("agencies.id", name=f"fk_{table}_agency_id"),
                    nullable=True))
        idx = f"ix_{table}_agency_id"
        if "agency_id" in _columns(table) and not _has_index(table, idx):
            try:
                op.create_index(idx, table, ["agency_id"])
            except Exception:
                pass


def downgrade():
    for table in TABLES:
        cols = _columns(table)
        if "agency_id" in cols:
            idx = f"ix_{table}_agency_id"
            if _has_index(table, idx):
                try:
                    op.drop_index(idx, table_name=table)
                except Exception:
                    pass
            with op.batch_alter_table(table) as batch:
                batch.drop_column("agency_id")
