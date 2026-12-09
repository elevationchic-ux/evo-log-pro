"""134 RBAC : materialise tous les codes catalogue manquants.

Les codes ``rh.delegation.*`` (delegations/suppleance, migration 132) ont
ete ajoutes au catalogue sans lignes ``permissions`` matérialisées — meme
oubli que les codes escalades avant la migration 131. Cette passe est
generique : elle insere TOUT code du catalogue absent de la table
(idempotent), ce qui couvre aussi les ajouts catalogue futurs.
"""
from alembic import op
import sqlalchemy as sa

revision = "134_rbac_catalog_materialisation"
down_revision = "133_agency_id_magasin_transport"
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
            "134: %d lignes permissions catalogue ajoutees", inserted)


def downgrade():
    # Lignes catalogue partagees : rien a retirer (cf. migration 131).
    pass
