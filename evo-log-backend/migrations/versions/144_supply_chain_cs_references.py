"""144 Supply chain : aligner les droits métier sur les parcours UI.

Le chef magasinier pilote les commandes fournisseur ; le magasinier garde
uniquement ses droits de réception. Le customer service qui crée une commande
peut lire les références fournisseur et article nécessaires.
"""
from alembic import op
import sqlalchemy as sa

revision = "144_supply_chain_cs_references"
down_revision = "143_cs_complet"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if not {"permissions", "roles", "role_permissions"} <= tables:
        return

    from app.core.permission_catalog import iter_permission_rows

    wanted = {
        "fournisseurs.referentiel.read",
        "magasin.stock.read",
        "supply_chain.commandes.*",
        "supply_chain.pilotage.read",
    }
    rows = {
        code: (domaine, module, sub_module, action)
        for code, domaine, module, sub_module, action in iter_permission_rows()
        if code in wanted
    }
    permissions = sa.table(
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
    role_permissions = sa.table(
        "role_permissions",
        sa.column("role_id", sa.Integer),
        sa.column("permission_id", sa.Integer),
    )

    permission_ids = {}
    for code in wanted:
        metadata = rows.get(code)
        if metadata is None:
            parts = code.split(".")
            if len(parts) != 3:
                raise RuntimeError(f"Code permission invalide : {code}")
            metadata = (None, parts[0], parts[1], parts[2])
        domaine, module, sub_module, action = metadata
        permission_id = bind.execute(
            sa.text("SELECT id FROM permissions WHERE code = :code"),
            {"code": code},
        ).scalar()
        if permission_id is None:
            result = bind.execute(permissions.insert().values(
                code=code,
                name=code,
                description=None,
                domaine=domaine,
                module=module,
                sub_module=sub_module,
                action=action,
                resource=sub_module,
            ))
            permission_id = result.inserted_primary_key[0]
        permission_ids[code] = permission_id

    roles = {
        name: bind.execute(
            sa.text(
                "SELECT id FROM roles WHERE name = :name "
                "AND company_id IS NULL"
            ),
            {"name": name},
        ).scalars().all()
        for name in ("MAGASINIER", "CHEF_MAGASIN", "RESPONSABLE_COMMERCIAL")
    }
    if any(not ids for ids in roles.values()):
        raise RuntimeError("Roles système supply chain absents après migration 142")

    revoked_codes = (
        permission_ids["supply_chain.commandes.*"],
        permission_ids["supply_chain.pilotage.read"],
    )
    for role_id in roles["MAGASINIER"]:
        bind.execute(
            sa.text(
                "DELETE FROM role_permissions "
                "WHERE role_id = :role_id AND permission_id IN (:commandes, :pilotage)"
            ),
            {
                "role_id": role_id,
                "commandes": revoked_codes[0],
                "pilotage": revoked_codes[1],
            },
        )

    grants = {
        "CHEF_MAGASIN": (
            "supply_chain.commandes.*",
            "supply_chain.pilotage.read",
        ),
        "RESPONSABLE_COMMERCIAL": (
            "fournisseurs.referentiel.read",
            "magasin.stock.read",
        ),
    }
    for role_name, codes in grants.items():
        for role_id in roles[role_name]:
            for code in codes:
                permission_id = permission_ids[code]
                already_granted = bind.execute(
                    sa.text(
                        "SELECT 1 FROM role_permissions "
                        "WHERE role_id = :role_id "
                        "AND permission_id = :permission_id"
                    ),
                    {"role_id": role_id, "permission_id": permission_id},
                ).first()
                if already_granted is None:
                    bind.execute(role_permissions.insert().values(
                        role_id=role_id,
                        permission_id=permission_id,
                    ))


def downgrade():
    pass
