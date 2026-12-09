"""131 RBAC : materialise les codes admin.*/superadmin.* du catalogue.

Les 61 codes admin.*/superadmin.* utilises par les routeurs ``*_deep``
plateforme (admin_c_deep, superadmin_c_deep, admin_tenant_c_deep) ont ete
catalogues dans ``app/core/permission_catalog.py`` (domaine ``plateforme``)
sans grant : ils restent reserves aux niveaux bypass (0/1) et superuser,
conformement a la doctrine documentee dans AGENTS.md.

Cette migration ne fait qu'INSERER les lignes ``permissions`` manquantes
(idempotent, meme pattern que 020) pour que la table, la matrice admin et
GET /permissions/catalog les exposent de facon auditable.
"""
from alembic import op
import sqlalchemy as sa

revision = "131_rbac_admin_superadmin_codes"
down_revision = "130_escalations"
branch_labels = None
depends_on = None

PERMISSIONS_TBL = sa.table(
    "permissions",
    sa.column("id", sa.Integer),
    sa.column("code", sa.String),
    sa.column("name", sa.String),
    sa.column("description", sa.String),
    sa.column("domaine", sa.String),
    sa.column("module", sa.String),
    sa.column("sub_module", sa.String),
    sa.column("action", sa.String),
    sa.column("resource", sa.String),
)


def upgrade():
    bind = op.get_bind()
    insp = sa.inspect(bind)
    if "permissions" not in set(insp.get_table_names()):
        return

    from app.core.permission_catalog import iter_permission_rows

    present = {
        r[0] for r in bind.execute(
            sa.text("SELECT code FROM permissions WHERE code IS NOT NULL"))
    }
    inserted = 0
    for code, domaine, module, sub, action in iter_permission_rows():
        if code in present:
            continue
        bind.execute(PERMISSIONS_TBL.insert().values(
            code=code, name=code, description=None, domaine=domaine,
            module=module, sub_module=sub, action=action, resource=sub,
        ))
        present.add(code)
        inserted += 1
    if inserted:
        import logging
        logging.getLogger("alembic").info(
            "131: %d lignes permissions catalogue ajoutees", inserted)


def downgrade():
    # Les lignes catalogue sont partagees ; on ne supprime rien (un rollback
    # de catalogue n'a pas de sens metier).
    pass
