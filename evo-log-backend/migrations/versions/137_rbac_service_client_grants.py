"""137 RBAC : materialise les codes service_client.commandes.* et les grants.

Le domaine customer service (module ``service_client``, sous-module
``commandes``) est ajoute au catalogue avec les grants :
  - RESPONSABLE_COMMERCIAL : + "service_client.*.*" (customer service
    complet : saisie, validation solvabilite, execution) ;
  - MAGASINIER / CHEF_MAGASIN : + "service_client.commandes.read"
    (visibilite des demandes pour execution, sans validation) ;
  - AUDITEUR : + "service_client.*.read" (lecture transversale).

Meme mecanisme additif/idempotent que 119/134 : reconcilie le
catalogue vers la base, sans jamais retirer ni sur-accorder.
"""
from alembic import op
import sqlalchemy as sa

revision = "137_rbac_service_client_grants"
down_revision = "136_demandes_retrait"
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
ROLES_TBL = sa.table(
    "roles",
    sa.column("id", sa.Integer),
    sa.column("name", sa.String),
    sa.column("description", sa.String),
    sa.column("level", sa.Integer),
    sa.column("company_id", sa.Integer),
    sa.column("modules_allowed", sa.Text),
    sa.column("is_active", sa.Boolean),
    sa.column("is_system", sa.Boolean),
)
ROLE_PERM_TBL = sa.table(
    "role_permissions",
    sa.column("role_id", sa.Integer),
    sa.column("permission_id", sa.Integer),
)


def _tables():
    return set(sa.inspect(op.get_bind()).get_table_names())


def upgrade():
    tables = _tables()
    if not {"permissions", "roles", "role_permissions"} <= tables:
        raise RuntimeError(
            "137 : tables RBAC (permissions/roles/role_permissions) absentes ; "
            "la migration 020 doit avoir ete appliquee avant."
        )

    from app.core.permission_catalog import ROLE_GRANTS, iter_permission_rows

    bind = op.get_bind()

    present = {
        r[0]
        for r in bind.execute(
            sa.text("SELECT code FROM permissions WHERE code IS NOT NULL")
        )
    }

    def _insert_perm(code, domaine=None, module=None, sub=None, action=None):
        bind.execute(
            PERMISSIONS_TBL.insert().values(
                code=code, name=code, description=None, domaine=domaine,
                module=module, sub_module=sub, action=action, resource=sub,
            )
        )
        present.add(code)

    # 1. Reflet du catalogue : tout code declare mais absent est cree.
    for code, domaine, module, sub, action in iter_permission_rows():
        if code not in present:
            _insert_perm(code, domaine, module, sub, action)

    # 2. Codes de grant (wildcards) non issus directement du catalogue.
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
            sa.text("SELECT id FROM roles WHERE name = :n"), {"n": name}
        ).first()
        return res[0] if res else None

    def _perm_id(code):
        res = bind.execute(
            sa.text("SELECT id FROM permissions WHERE code = :c"), {"c": code}
        ).first()
        return res[0] if res else None

    # 3 + 4. Roles metier systeme (cree si absent) + liens manquants.
    import json

    for nom, _niveau, _description, codes in ROLE_GRANTS:
        rid = _role_id(nom)
        if rid is None:
            niveau, description, _codes = grants_by_role[nom]
            mods = sorted({c.split(".")[0] for c in codes})
            bind.execute(
                ROLES_TBL.insert().values(
                    name=nom, description=description, level=niveau, company_id=None,
                    modules_allowed=json.dumps(mods), is_active=True, is_system=True,
                )
            )
            rid = _role_id(nom)
        existing_links = {
            r[0]
            for r in bind.execute(
                sa.text("SELECT permission_id FROM role_permissions WHERE role_id = :r"),
                {"r": rid},
            )
        }
        for code in codes:
            pid = _perm_id(code)
            if pid is not None and pid not in existing_links:
                bind.execute(
                    ROLE_PERM_TBL.insert().values(role_id=rid, permission_id=pid)
                )
                existing_links.add(pid)


def downgrade():
    # Additif par convention : on ne retrace pas l'etat anterieur.
    pass
