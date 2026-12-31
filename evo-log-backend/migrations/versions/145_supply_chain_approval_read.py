"""145 Supply chain : permettre au DAF de contrôler et décider les commandes.

L'approbation des commandes fournisseur manuelles est séparée de leur création.
"""
from alembic import op
import sqlalchemy as sa

revision = "145_supply_chain_approval_read"
down_revision = "144_supply_chain_cs_references"
branch_labels = None
depends_on = None


def upgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if not {"permissions", "roles", "role_permissions"} <= tables:
        return

    code = "supply_chain.commandes.read"
    permission_id = bind.execute(
        sa.text("SELECT id FROM permissions WHERE code = :code"),
        {"code": code},
    ).scalar()
    if permission_id is None:
        permissions = sa.table(
            "permissions",
            sa.column("id", sa.Integer),
            sa.column("code", sa.String),
            sa.column("name", sa.String),
            sa.column("domaine", sa.String),
            sa.column("module", sa.String),
            sa.column("sub_module", sa.String),
            sa.column("action", sa.String),
            sa.column("resource", sa.String),
        )
        result = bind.execute(permissions.insert().values(
            code=code,
            name=code,
            domaine="supply_chain",
            module="supply_chain",
            sub_module="commandes",
            action="read",
            resource="commandes",
        ))
        permission_id = result.inserted_primary_key[0]

    role_ids = bind.execute(
        sa.text(
            "SELECT id FROM roles "
            "WHERE name = 'DIRECTEUR_FINANCIER' AND company_id IS NULL"
        )
    ).scalars().all()
    if not role_ids:
        raise RuntimeError("Rôle système DIRECTEUR_FINANCIER absent")

    for role_id in role_ids:
        already_granted = bind.execute(
            sa.text(
                "SELECT 1 FROM role_permissions "
                "WHERE role_id = :role_id AND permission_id = :permission_id"
            ),
            {"role_id": role_id, "permission_id": permission_id},
        ).first()
        if already_granted is None:
            bind.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "VALUES (:role_id, :permission_id)"
                ),
                {"role_id": role_id, "permission_id": permission_id},
            )


def downgrade():
    pass
