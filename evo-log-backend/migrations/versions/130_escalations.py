"""130_escalations

Moteur d'escalades generique :
- ``escalation_policies`` : regles par tenant (domaine, paliers roles +
  delais cumules, seuil de severite). ``company_id NULL`` = politique
  plateforme partagee.
- ``escalations`` : dossiers materialises (domaine, entite, niveau,
  role cible, statut, deadline). Contrainte unique
  (domaine, entite_type, entite_id, niveau) = idempotence du scan.

Idempotent : CREATE TABLE IF NOT EXISTS equivalents via inspection.

Revision ID: 130_escalations
Revises: 129_seed_cadc_breakglass
"""
from alembic import op
import sqlalchemy as sa


revision = "130_escalations"
down_revision = "129_seed_cadc_breakglass"
branch_labels = None
depends_on = None


def _existing(bind):
    return set(sa.inspect(bind).get_table_names())


def upgrade() -> None:
    bind = op.get_bind()
    existing = _existing(bind)

    if "escalation_policies" not in existing:
        op.create_table(
            "escalation_policies",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("company_id", sa.Integer(),
                      sa.ForeignKey("companies.id"), nullable=True, index=True),
            sa.Column("domaine", sa.String(50), nullable=False, index=True),
            sa.Column("libelle", sa.String(200), nullable=True),
            sa.Column("description", sa.Text(), nullable=True),
            sa.Column("paliers", sa.JSON(), nullable=True),
            sa.Column("severite_min", sa.String(20), nullable=True,
                      server_default="normale"),
            sa.Column("actif", sa.Boolean(), nullable=False, server_default=sa.true()),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), onupdate=sa.func.now()),
        )

    if "escalations" not in existing:
        op.create_table(
            "escalations",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("company_id", sa.Integer(),
                      sa.ForeignKey("companies.id"), nullable=True, index=True),
            sa.Column("policy_id", sa.Integer(),
                      sa.ForeignKey("escalation_policies.id"), nullable=True, index=True),
            sa.Column("domaine", sa.String(50), nullable=False, index=True),
            sa.Column("entite_type", sa.String(60), nullable=False),
            sa.Column("entite_id", sa.Integer(), nullable=False),
            sa.Column("niveau", sa.Integer(), nullable=False, server_default="1"),
            sa.Column("role_cible", sa.String(80), nullable=False),
            sa.Column("motif", sa.String(300), nullable=True),
            sa.Column("statut", sa.String(20), nullable=False,
                      server_default="ouverte", index=True),
            sa.Column("deadline_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("assigne_a", sa.Integer(),
                      sa.ForeignKey("users.id"), nullable=True),
            sa.Column("notifie_le", sa.DateTime(timezone=True), nullable=True),
            sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("resolved_by", sa.Integer(),
                      sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True),
                      server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), onupdate=sa.func.now()),
            sa.UniqueConstraint("domaine", "entite_type", "entite_id", "niveau",
                                name="uq_escalation_entite_niveau"),
        )


def downgrade() -> None:
    bind = op.get_bind()
    existing = _existing(bind)
    if "escalations" in existing:
        op.drop_table("escalations")
    if "escalation_policies" in existing:
        op.drop_table("escalation_policies")
