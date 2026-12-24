"""139 Demandes de transport client (customer service).

Table ``demandes_transport`` : besoin client (camions, destination,
periode) saisie en proforma ``soumise`` sans prix ; le customer service
cause puis ``tarife`` (forfait) - jamais de tarif invente - puis
``confirme``. Notifications in-app vers le departement transport et le
CS (canal B2B).

SQLite-rejouable : contrainte unique inline dans create_table, aucune
operation ALTER avec contrainte.
"""
from alembic import op
import sqlalchemy as sa

revision = "139_demandes_transport"
down_revision = "138_bl_marchandises_navire_client"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "demandes_transport" in set(insp.get_table_names()):
        return
    op.create_table(
        "demandes_transport",
        sa.UniqueConstraint("company_id", "reference", name="uix_demande_transport_ref"),
        sa.Column("id", sa.Integer, primary_key=True),
        sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=True),
        sa.Column("reference", sa.String(50), nullable=False),
        sa.Column("client_id", sa.Integer, sa.ForeignKey("clients.id"), nullable=False),
        sa.Column("article_id", sa.Integer, sa.ForeignKey("articles.id"), nullable=True),
        sa.Column("quantite", sa.Numeric(15, 3), nullable=True),
        sa.Column("unite", sa.String(20), server_default="sacs"),
        sa.Column("tonnage", sa.Numeric(15, 3), nullable=True),
        sa.Column("nb_camions", sa.Integer, nullable=True),
        sa.Column("type_camion", sa.String(50), nullable=True),
        sa.Column("origine", sa.String(200), nullable=True),
        sa.Column("destination", sa.String(200), nullable=True),
        sa.Column("point_dechargement", sa.String(200), nullable=True),
        sa.Column("date_debut", sa.Date, nullable=True),
        sa.Column("date_fin", sa.Date, nullable=True),
        sa.Column("mode_tarif", sa.String(30), server_default="forfait"),
        sa.Column("prix_forfait", sa.Numeric(15, 2), nullable=True),
        sa.Column("tarif_motif", sa.Text, nullable=True),
        sa.Column("canal", sa.String(30), server_default="customer_service"),
        sa.Column("statut", sa.String(20), server_default="soumise", nullable=False),
        sa.Column("date_demande", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("demande_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("tarif_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("date_tarification", sa.DateTime(timezone=True), nullable=True),
        sa.Column("confirme_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("date_confirmation", sa.DateTime(timezone=True), nullable=True),
        sa.Column("annule_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("date_annulation", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motif_annulation", sa.Text, nullable=True),
        sa.Column("refuse_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("date_refus", sa.DateTime(timezone=True), nullable=True),
        sa.Column("motif_refus", sa.Text, nullable=True),
        sa.Column("notes", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), onupdate=sa.func.now()),
    )
    op.create_index("ix_demandes_transport_company_id", "demandes_transport", ["company_id"])
    op.create_index("ix_demandes_transport_reference", "demandes_transport", ["reference"])
    op.create_index("ix_demandes_transport_client_id", "demandes_transport", ["client_id"])
    op.create_index("ix_demandes_transport_statut", "demandes_transport", ["statut"])

    # RBAC : materialise les codes service_client.transport.* et les
    # grants (RESPONSABLE_COMMERCIAL via wildcard, CHEF_PARC et
    # DISPATCHER en lecture) - reconciliation additive/idempotente,
    # meme mecanisme que 137/138.
    if {"permissions", "roles", "role_permissions"} <= set(insp.get_table_names()):
        from app.core.permission_catalog import ROLE_GRANTS, iter_permission_rows

        PERMISSIONS_TBL = sa.table(
            "permissions",
            sa.column("id", sa.Integer), sa.column("code", sa.String),
            sa.column("name", sa.String), sa.column("description", sa.String),
            sa.column("domaine", sa.String), sa.column("module", sa.String),
            sa.column("sub_module", sa.String), sa.column("action", sa.String),
            sa.column("resource", sa.String))
        ROLES_TBL = sa.table(
            "roles",
            sa.column("id", sa.Integer), sa.column("name", sa.String),
            sa.column("description", sa.String), sa.column("level", sa.Integer),
            sa.column("company_id", sa.Integer), sa.column("modules_allowed", sa.Text),
            sa.column("is_active", sa.Boolean), sa.column("is_system", sa.Boolean))
        ROLE_PERM_TBL = sa.table(
            "role_permissions",
            sa.column("role_id", sa.Integer), sa.column("permission_id", sa.Integer))

        present = {
            r[0] for r in bind.execute(
                sa.text("SELECT code FROM permissions WHERE code IS NOT NULL"))
        }

        def _insert_perm(code, domaine=None, module=None, sub=None, action=None):
            bind.execute(PERMISSIONS_TBL.insert().values(
                code=code, name=code, description=None, domaine=domaine,
                module=module, sub_module=sub, action=action, resource=sub))
            present.add(code)

        for code, domaine, module, sub, action in iter_permission_rows():
            if code not in present:
                _insert_perm(code, domaine, module, sub, action)

        grants_by_role = {}
        for nom, niveau, description, codes in ROLE_GRANTS:
            grants_by_role[nom] = (niveau, description, codes)
            for code in codes:
                if code in present:
                    continue
                if code.count(".") == 2:
                    module, sub, action = code.split(".")
                else:
                    module, sub, action = code, "*", "*"
                _insert_perm(code, None, module, sub, action)

        def _role_id(name):
            res = bind.execute(
                sa.text("SELECT id FROM roles WHERE name = :n"), {"n": name}).first()
            return res[0] if res else None

        def _perm_id(code):
            res = bind.execute(
                sa.text("SELECT id FROM permissions WHERE code = :c"), {"c": code}).first()
            return res[0] if res else None

        import json
        for nom, _niveau, _description, codes in ROLE_GRANTS:
            rid = _role_id(nom)
            if rid is None:
                niveau, description, _codes = grants_by_role[nom]
                mods = sorted({c.split(".")[0] for c in codes})
                bind.execute(ROLES_TBL.insert().values(
                    name=nom, description=description, level=niveau, company_id=None,
                    modules_allowed=json.dumps(mods), is_active=True, is_system=True))
                rid = _role_id(nom)
            existing = {
                r[0] for r in bind.execute(
                    sa.text("SELECT permission_id FROM role_permissions WHERE role_id = :r"),
                    {"r": rid})
            }
            for code in codes:
                pid = _perm_id(code)
                if pid is not None and pid not in existing:
                    bind.execute(ROLE_PERM_TBL.insert().values(
                        role_id=rid, permission_id=pid))
                    existing.add(pid)


def downgrade():
    op.drop_table("demandes_transport")
