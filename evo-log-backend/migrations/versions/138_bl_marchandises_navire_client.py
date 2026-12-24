"""138 Navire.client_id + B/L par marchandise + grants connaissement.

- ``navires.client_id`` : le navire est rattache a un client
  (donneur d'ordre), cree par le customer service, consomme par
  l'acconage.
- ``bl_marchandises`` : plusieurs B/L par navire, chacun avec son
  numero et sa marchandise (code article) - le customer service
  declare, l'acconage consomme.
- RBAC : codes ``acconage.connaissement.read/delete`` et
  ``acconage.packing_list.read`` materialises + grants
  (RESPONSABLE_COMMERCIAL : connaissement + navire ; OPERATEUR_ACCONAGE :
  lecture B/L et packing list) - reconciliation additive/idempotente.
"""
from alembic import op
import sqlalchemy as sa

revision = "138_bl_marchandises_navire_client"
down_revision = "137_rbac_service_client_grants"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())

    if "navires" in tables:
        cols = {c["name"] for c in insp.get_columns("navires")}
        if "client_id" not in cols:
            # batch_alter_table : SQLite ne sait pas ALTER ADD CONSTRAINT
            # (copie-deplace), Postgres rend un ALTER classique.
            with op.batch_alter_table("navires") as batch:
                batch.add_column(sa.Column("client_id", sa.Integer, nullable=True))
                batch.create_foreign_key(
                    "fk_navires_client_id", "clients", ["client_id"], ["id"])
            op.create_index("ix_navires_client_id", "navires", ["client_id"])

    if "bl_marchandises" not in tables:
        op.create_table(
            "bl_marchandises",
            sa.UniqueConstraint("company_id", "numero_bl", name="uix_blmarch_company_numero"),
            sa.Column("id", sa.Integer, primary_key=True),
            sa.Column("company_id", sa.Integer, sa.ForeignKey("companies.id"), nullable=True),
            sa.Column("numero_bl", sa.String(50), nullable=False),
            sa.Column("navire_id", sa.Integer, sa.ForeignKey("navires.id"), nullable=False),
            sa.Column("escale_id", sa.Integer, sa.ForeignKey("escales.id"), nullable=True),
            sa.Column("client_id", sa.Integer, sa.ForeignKey("clients.id"), nullable=True),
            sa.Column("article_id", sa.Integer, sa.ForeignKey("articles.id"), nullable=True),
            sa.Column("designation_marchandise", sa.String(200), nullable=True),
            sa.Column("quantite", sa.Numeric(15, 3), nullable=True),
            sa.Column("unite", sa.String(20), server_default="sacs"),
            sa.Column("conditionnement", sa.String(80), nullable=True),
            sa.Column("poids_total_kg", sa.Numeric(15, 3), nullable=True),
            sa.Column("volume_m3", sa.Numeric(15, 3), nullable=True),
            sa.Column("nombre_colis", sa.Integer, nullable=True),
            sa.Column("statut", sa.String(20), server_default="declare"),
            sa.Column("date_emission", sa.Date, nullable=True),
            sa.Column("notes", sa.Text, nullable=True),
            sa.Column("cree_par", sa.Integer, sa.ForeignKey("users.id"), nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
            sa.Column("updated_at", sa.DateTime(timezone=True), onupdate=sa.func.now()),
        )
        op.create_index("ix_bl_marchandises_company_id", "bl_marchandises", ["company_id"])
        op.create_index("ix_bl_marchandises_numero_bl", "bl_marchandises", ["numero_bl"])
        op.create_index("ix_bl_marchandises_navire_id", "bl_marchandises", ["navire_id"])
        op.create_index("ix_bl_marchandises_statut", "bl_marchandises", ["statut"])

    # RBAC : materialisation catalogue + grants (meme mecanisme que 137).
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
    op.drop_table("bl_marchandises")
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "navires" in set(insp.get_table_names()):
        cols = {c["name"] for c in insp.get_columns("navires")}
        if "client_id" in cols:
            op.drop_index("ix_navires_client_id", table_name="navires")
            op.drop_column("navires", "client_id")
