"""136 Demandes de retrait client (customer service).

Table ``demandes_retrait`` : workflow blocage -> validation CS
(solvabilite) -> execution -> bon de livraison multi-signataires.
"""
from alembic import op
import sqlalchemy as sa

revision = "136_demandes_retrait"
down_revision = "135_parametres_fiscaux"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "demandes_retrait" in set(insp.get_table_names()):
        return
    op.create_table(
        "demandes_retrait",
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=True),
        sa.Column("reference", sa.String(50), nullable=False),
        sa.Column("client_id", sa.Integer, sa.ForeignKey("clients.id"), nullable=False),
        sa.Column("article_id", sa.Integer, sa.ForeignKey("articles.id"), nullable=False),
        sa.Column("quantite", sa.Numeric(15, 3), nullable=False),
        sa.Column("unite", sa.String(20), server_default="sacs"),
        sa.Column("conditionnement", sa.String(80), nullable=True),
        sa.Column("entrepot_id", sa.Integer, sa.ForeignKey("entrepots.id"), nullable=True),
        sa.Column("navire_id", sa.Integer, sa.ForeignKey("navires.id"), nullable=True),
        sa.Column("escale_id", sa.Integer, sa.ForeignKey("escales.id"), nullable=True),
        sa.Column("use_camions_societe", sa.Boolean, server_default=sa.false()),
        sa.Column("vehicules", sa.Text, nullable=True),
        sa.Column("canal", sa.String(30), server_default="customer_service"),
        sa.Column("statut", sa.String(20), server_default="bloquee", nullable=False),
        sa.Column("date_demande", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("demande_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("valide_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("date_validation", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motif_validation", sa.Text, nullable=True),
        sa.Column("rejete_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("date_rejet", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motif_rejet", sa.Text, nullable=True),
        sa.Column("execute_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("date_execution", sa.DateTime(timezone=True), nullable=True),
        sa.Column("reference_bon", sa.String(50), nullable=True),
        sa.Column("bon_livraison", sa.Text, nullable=True),
        sa.Column("signatures", sa.Text, nullable=True),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), onupdate=sa.func.now()),
    )
    op.create_index("ix_demandes_retrait_company_id", "demandes_retrait", ["company_id"])
    op.create_index("ix_demandes_retrait_reference", "demandes_retrait", ["reference"])
    op.create_index("ix_demandes_retrait_client_id", "demandes_retrait", ["client_id"])
    op.create_index("ix_demandes_retrait_statut", "demandes_retrait", ["statut"])
    op.create_unique_constraint(
        "uix_demande_retrait_ref", "demandes_retrait", ["company_id", "reference"])


def downgrade():
    op.drop_table("demandes_retrait")
