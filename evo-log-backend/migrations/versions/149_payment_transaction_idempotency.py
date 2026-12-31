"""Prevent duplicate payment requests within a tenant scope.

Revision ID: 149_payment_transaction_idempotency
"""
from alembic import op
import sqlalchemy as sa


revision = "149_payment_transaction_idempotency"
down_revision = "148_article_client_associations"
branch_labels = None
depends_on = None


def _has_duplicates(bind, column):
    duplicate = bind.execute(sa.text(
        f"""
        SELECT {column}, provider, reference
        FROM payment_transactions
        WHERE {column} IS NOT NULL
        GROUP BY {column}, provider, reference
        HAVING COUNT(*) > 1
        LIMIT 1
        """
    )).first()
    if duplicate:
        raise RuntimeError(
            "Cannot add payment idempotency index: duplicate tenant/provider/reference "
            f"exists for {column}={duplicate[0]}, provider={duplicate[1]}, "
            f"reference={duplicate[2]!r}. Resolve duplicate records before migrating."
        )


def upgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "payment_transactions" not in tables:
        return

    indexes = {
        index["name"] for index in sa.inspect(bind).get_indexes("payment_transactions")
    }
    constraints = {
        constraint.get("name")
        for constraint in sa.inspect(bind).get_unique_constraints("payment_transactions")
    }
    if "uq_payment_tx_company_provider_ref" not in indexes and \
            "uq_payment_tx_company_provider_ref" not in constraints:
        _has_duplicates(bind, "company_id")
        op.create_index(
            "uq_payment_tx_company_provider_ref",
            "payment_transactions",
            ["company_id", "provider", "reference"],
            unique=True,
        )
    if "uq_payment_tx_org_provider_ref" not in indexes and \
            "uq_payment_tx_org_provider_ref" not in constraints:
        _has_duplicates(bind, "organization_id")
        op.create_index(
            "uq_payment_tx_org_provider_ref",
            "payment_transactions",
            ["organization_id", "provider", "reference"],
            unique=True,
        )


def downgrade():
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "payment_transactions" not in tables:
        return
    indexes = {
        index["name"] for index in sa.inspect(bind).get_indexes("payment_transactions")
    }
    for name in (
        "uq_payment_tx_org_provider_ref",
        "uq_payment_tx_company_provider_ref",
    ):
        if name in indexes:
            op.drop_index(name, table_name="payment_transactions")
