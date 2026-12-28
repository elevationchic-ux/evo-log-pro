"""142 Supply chain : catalogue de permissions + grants.

Materialise ``supply_chain.pilotage.read`` et ``supply_chain.commandes.*``
(presentes dans ``permission_catalog.py``) et applique les grants
ROLE_GRANTS - reconciliation additive/idempotente, meme mecanisme que
les migrations 137/138/139/140.
"""
from alembic import op
import sqlalchemy as sa

revision = "142_supply_chain_perms"
down_revision = "141_demande_transport_mission"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    tables = set(insp.get_table_names())
    if not {"permissions", "roles", "role_permissions"} <= tables:
        return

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
    # Les grants de permissions sont additifs par nature ; on ne retire
    # pas les lignes (coherence avec les migrations RBAC precedentes).
    pass
