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
        # Colonne sans FK inline puis contrainte nommee : le batch SQLite
        # (copie-deplace) exige un nom sur les ForeignKeyConstraint.
        batch.add_column(sa.Column("mission_id", sa.Integer, nullable=True))
        batch.create_foreign_key(
            "fk_demande_transport_mission", "missions",
            ["mission_id"], ["id"])
        batch.create_index("ix_demandes_transport_mission_id",
                           ["mission_id"])


def downgrade():
    # L'index est supprime hors batch (SQLite batch ne connait pas les
    # index crees par create_index), puis la colonne par copie-deplace.
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "demandes_transport" in insp.get_table_names():
        indexes = {i["name"] for i in insp.get_indexes("demandes_transport")}
        if "ix_demandes_transport_mission_id" in indexes:
            op.drop_index("ix_demandes_transport_mission_id",
                          table_name="demandes_transport")
        cols = {c["name"] for c in insp.get_columns("demandes_transport")}
        if "mission_id" not in cols:
            return
    # La colonne emporte sa cle etrangere lors de la copie-deplace ;
    # drop_constraint n'est pas requis (et echouerait : SQLite ne
    # reflete pas les FK dans le batch).
    with op.batch_alter_table("demandes_transport") as batch:
        batch.drop_column("mission_id")
