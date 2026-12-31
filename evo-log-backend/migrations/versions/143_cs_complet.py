"""143 Customer service complet : journal d'audit, assignation,
reclamations et pilotage.

- ``cs_actions`` : journal immuable des evenements CS (creation,
  assignation, validation, rejet, execution, signature, tarification,
  mission, levee, instruction/resolution de reclamation).
- ``assigne_a`` sur ``demandes_retrait`` et ``demandes_transport``.
- ``reclamations`` : litiges clients (avarie/manquant/retard/perte/
  dommage/autre) avec workflow declaree -> en_instruction -> resolue ->
  cloturee / refusee.
- RBAC : materialise ``service_client.reclamations.*`` et
  ``service_client.pilotage.read`` + grants (meme mecanisme que 137-142).

SQLite-rejouable : create_table idempotent, colonnes via
batch_alter_table, contraintes inline.
"""
from alembic import op
import sqlalchemy as sa

revision = "143_cs_complet"
down_revision = "142_supply_chain_perms"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    # --- Journal d'audit ---
    if "cs_actions" not in tables:
        op.create_table(
            "cs_actions",
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=True),
            sa.Column("entite_type", sa.String(30), nullable=False),
            sa.Column("entite_id", sa.Integer, nullable=False),
            sa.Column("reference", sa.String(50), nullable=True),
            sa.Column("action", sa.String(60), nullable=False),
            sa.Column("details", sa.Text, nullable=True),
            sa.Column("user_id", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
        )
        op.create_index("ix_cs_actions_company_id", "cs_actions", ["company_id"])
        op.create_index("ix_cs_actions_entite_type", "cs_actions", ["entite_type"])
        op.create_index("ix_cs_actions_entite_id", "cs_actions", ["entite_id"])
        op.create_index("ix_cs_actions_created_at", "cs_actions", ["created_at"])

    # --- Assignation agent CS ---
    for table in ("demandes_retrait", "demandes_transport"):
        if table in tables:
            cols = {c["name"] for c in insp.get_columns(table)}
            if "assigne_a" not in cols:
                with op.batch_alter_table(table) as batch:
                    batch.add_column(sa.Column(
                        "assigne_a", sa.Integer,
                        sa.ForeignKey("users.id", name=f"fk_{table}_assigne_a"),
                        nullable=True))

    # --- Reclamations ---
    if "reclamations" not in tables:
        op.create_table(
            "reclamations",
            sa.UniqueConstraint("company_id", "reference", name="uix_reclamation_ref"),
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=True),
            sa.Column("reference", sa.String(50), nullable=False),
            sa.Column("client_id", sa.Integer, sa.ForeignKey("clients.id"), nullable=False),
            sa.Column("type_reclamation", sa.String(30), nullable=False),
            sa.Column("gravite", sa.String(20), server_default="normale", nullable=False),
            sa.Column("description", sa.Text, nullable=False),
            sa.Column("montant_reclame", sa.Numeric(15, 2), nullable=True),
            sa.Column("demande_retrait_id", sa.Integer, sa.ForeignKey("demandes_retrait.id"), nullable=True),
            sa.Column("demande_transport_id", sa.Integer, sa.ForeignKey("demandes_transport.id"), nullable=True),
            sa.Column("statut", sa.String(20), server_default="declaree", nullable=False),
            sa.Column("canal", sa.String(30), server_default="customer_service"),
            sa.Column("assigne_a", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("date_declaration", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("declare_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("instruit_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("date_instruction", sa.DateTime(timezone=True), nullable=True),
            sa.Column("resolu_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("date_resolution", sa.DateTime(timezone=True), nullable=True),
            sa.Column("resolution", sa.Text, nullable=True),
            sa.Column("montant_indemnite", sa.Numeric(15, 2), nullable=True),
            sa.Column("refuse_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("date_refus", sa.DateTime(timezone=True), nullable=True),
            sa.Column("motif_refus", sa.Text, nullable=True),
            sa.Column("clos_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("date_cloture", sa.DateTime(timezone=True), nullable=True),
            sa.Column("notes", sa.Text, nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), onupdate=sa.func.now()),
        )
        op.create_index("ix_reclamations_company_id", "reclamations", ["company_id"])
        op.create_index("ix_reclamations_reference", "reclamations", ["reference"])
        op.create_index("ix_reclamations_client_id", "reclamations", ["client_id"])
        op.create_index("ix_reclamations_statut", "reclamations", ["statut"])

    # --- RBAC : materialise les nouveaux codes + grants ---
    if {"permissions", "roles", "role_permissions"} <= tables:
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

        def _role_id(name):
            res = bind.execute(
                sa.text("SELECT id FROM roles WHERE name = :n"), {"n": name}).first()
            return res[0] if res else None

        def _perm_id(code):
            res = bind.execute(
                sa.text("SELECT id FROM permissions WHERE code = :c"), {"c": code}).first()
            return res[0] if res else None

        import json
        for nom, niveau, description, codes in ROLE_GRANTS:
            rid = _role_id(nom)
            if rid is None:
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
                if code not in present:
                    if code.count(".") == 2:
                        module, sub, action = code.split(".")
                    else:
                        module, sub, action = code, "*", "*"
                    _insert_perm(code, None, module, sub, action)
                pid = _perm_id(code)
                if pid is not None and pid not in existing:
                    bind.execute(ROLE_PERM_TBL.insert().values(
                        role_id=rid, permission_id=pid))
                    existing.add(pid)


def downgrade():
    op.drop_table("reclamations")
    op.drop_table("cs_actions")
    with op.batch_alter_table("demandes_transport") as batch:
        batch.drop_column("assigne_a")
    with op.batch_alter_table("demandes_retrait") as batch:
        batch.drop_column("assigne_a")
