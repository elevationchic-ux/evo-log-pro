from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock
import hashlib

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.routers.v1 import e_invoicing, subscription
from app.utils.tenant import TenantContext


class _Query:
    def __init__(self, record):
        self.record = record

    def filter(self, *_args):
        return self

    def first(self):
        return self.record


class _DB:
    def __init__(self, record=None):
        self.record = record

    def query(self, _model):
        return _Query(self.record)


def test_invoice_verification_does_not_disclose_invoice_or_customer_data():
    record = SimpleNamespace(
        fiscal_hash="a" * 64,
        invoice_number="INV-PRIVATE",
        client_niu="NIU-PRIVATE",
        total_ttc=999999,
        algorithm="SHA-256",
        provider="dgi",
        statut="transmis",
        signed_at=datetime(2026, 1, 1),
    )

    result = e_invoicing.verify_e_invoice(record.fiscal_hash, _DB(record))

    assert result["valide"] is True
    assert result["provider"] == "local"
    assert result["opposable_dgi"] is False
    assert "invoice_number" not in result
    assert "client_niu" not in result
    assert "total_ttc" not in result


def test_invoice_canonical_form_is_unambiguous_with_delimiter_characters():
    first = e_invoicing.EInvoiceSignRequestSchema(
        invoice_number="a|b",
        client_niu="c",
        total_ht=1,
        total_tva=0,
        total_ttc=1,
    )
    second = e_invoicing.EInvoiceSignRequestSchema(
        invoice_number="a",
        client_niu="b|c",
        total_ht=1,
        total_tva=0,
        total_ttc=1,
    )

    assert e_invoicing._canonical(first) != e_invoicing._canonical(second)


def test_invoice_signing_remains_idempotent_for_existing_legacy_seals():
    payload = e_invoicing.EInvoiceSignRequestSchema(
        invoice_number="INV-OLD",
        client_niu="NIU-1",
        total_ht=100,
        total_tva=19.25,
        total_ttc=119.25,
    )
    legacy_hash = hashlib.sha256(
        e_invoicing._legacy_canonical(payload).encode("utf-8")
    ).hexdigest()
    record = SimpleNamespace(
        invoice_number=payload.invoice_number,
        client_niu=payload.client_niu,
        total_ht=payload.total_ht,
        total_tva=payload.total_tva,
        total_ttc=payload.total_ttc,
        fiscal_hash=legacy_hash,
        algorithm="SHA-256",
        provider="local",
        statut="scelle",
    )

    class HashQuery:
        def filter(self, criterion):
            self.hash_value = criterion.right.value
            return self

        def first(self):
            return record if self.hash_value == legacy_hash else None

    class HashDB:
        def query(self, _model):
            return HashQuery()

        def commit(self):
            raise AssertionError("Existing invoice seal must not be written again")

    result = e_invoicing.sign_normalized_e_invoice(
        payload,
        SimpleNamespace(organization_id=1),
        HashDB(),
    )

    assert result["fiscal_hash"] == legacy_hash
    assert result["deja_scelle"] is True


def test_subscription_upgrade_requires_admin_dependency_and_does_not_activate_without_payment():
    route = next(route for route in subscription.router.routes if route.path == "/upgrade")
    assert any(dep.call is subscription.require_organization_admin for dep in route.dependant.dependencies)

    org = SimpleNamespace(plan="STARTER", status="ACTIVE", max_users=15, allowed_modules=[])
    db = Mock()
    with pytest.raises(HTTPException) as exc_info:
        subscription.upgrade_subscription(
            subscription.UpgradePlanSchema(target_plan="ENTERPRISE"),
            SimpleNamespace(organization=org),
            db,
        )

    assert exc_info.value.status_code == 503
    assert org.plan == "STARTER"
    db.commit.assert_not_called()


def test_organization_admin_must_belong_to_active_organization():
    org = SimpleNamespace(id=12)
    matching_admin = SimpleNamespace(
        organization_id=12,
        effective_role_level=1,
        is_superuser=False,
    )
    other_admin = SimpleNamespace(
        organization_id=13,
        effective_role_level=1,
        is_superuser=False,
    )

    assert subscription.require_organization_admin(TenantContext(org, matching_admin)).user is matching_admin
    with pytest.raises(HTTPException) as exc_info:
        subscription.require_organization_admin(TenantContext(org, other_admin))
    assert exc_info.value.status_code == 403


def test_unlinked_mobile_money_callback_fails_closed():
    with pytest.raises(HTTPException) as exc_info:
        subscription._require_linked_subscription_checkout()

    assert exc_info.value.status_code == 503


def test_subscription_rejects_unsupported_billing_cycle_and_payment_method():
    with pytest.raises(ValidationError):
        subscription.UpgradePlanSchema(target_plan="BUSINESS", billing_cycle="WEEKLY")

    with pytest.raises(ValidationError):
        subscription.UpgradePlanSchema(
            target_plan="BUSINESS",
            payment_method="MOBILE_MONEY",
        )
