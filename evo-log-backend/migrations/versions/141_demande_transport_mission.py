"""141 Demandes transport : lien vers la mission de planification.

``demandes_transport.mission_id`` : une fois la demande confirmee, le
customer service la planifie en mission reelle (creee depuis la demande
ou mission existante rattachee). SQLite-rejouable : batch_alter_table
(copie-deplace) pour la colonne + cle etrangere.
"""
from alembic import op
import sqlalchemy as sa

revision = "141_demande_transport_mission"
down_revision = "140_nantissements"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "demandes_transport" not in insp.get_table_names():
        return
    cols = {c["name"] for c in insp.get_columns("demandes_transport")}
    if "mission_id" in cols:
        return
    with op.batch_alter_table("demandes_transport") as batch:
        batch.add_column(sa.Column(
            "mission_id", sa.Integer, sa.ForeignKey("missions.id"), nullable=True))
        batch.create_index("ix_demandes_transport_mission_id",
                           ["mission_id"])


def downgrade():
    with op.batch_alter_table("demandes_transport") as batch:
        batch.drop_index("ix_demandes_transport_mission_id")
        batch.drop_column("mission_id")
