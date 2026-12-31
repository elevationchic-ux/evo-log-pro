import pytest
from pydantic import ValidationError
from types import SimpleNamespace
from fastapi import HTTPException
from sqlalchemy import create_engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import sessionmaker

from app.routers.v1 import paiement_local
from app.services.paiement_local import BanqueLocaleService, OrangeMoneyService, lister_paiements
from app.models.advanced_crud import PaymentTransaction


@pytest.mark.parametrize(
    ("route_path", "payload_model", "payload", "endpoint", "service", "method"),
    [
        (
            "/orange-money",
            paiement_local.OrangeMoneyRequest,
            {
                "numero": "699123456",
                "montant": 50000,
                "reference": "PAY-ORANGE-1",
                "description": "Facture",
            },
            paiement_local.initier_orange_money,
            paiement_local.OrangeMoneyService,
            "initier_paiement",
        ),
        (
            "/mtn",
            paiement_local.MTNRequest,
            {
                "numero": "677987654",
                "montant": 75000,
                "reference": "PAY-MTN-1",
                "description": "Facture",
            },
            paiement_local.initier_mtn,
            paiement_local.MTNMobileMoneyService,
            "initier_paiement",
        ),
        (
            "/virement",
            paiement_local.BankTransferRequest,
            {
                "banque": "BICEC",
                "compte": "CM0012345",
                "montant": 100000,
                "beneficiaire": "Fournisseur",
                "reference": "PAY-BANK-1",
                "motif": "Facture",
            },
            paiement_local.initier_virement,
            paiement_local.BanqueLocaleService,
            "initier_virement",
        ),
    ],
)
def test_payment_frontend_json_contract(
    monkeypatch, route_path, payload_model, payload, endpoint, service, method
):
    called = {}

    def fake_service(**kwargs):
        called.update(kwargs)
        return {"statut": "BROUILLON"}

    monkeypatch.setattr(service, method, fake_service)

    route = next(route for route in paiement_local.router.routes if route.path == route_path)
    assert len(route.dependant.body_params) == 1
    assert route.dependant.body_params[0].type_ is payload_model

    response = endpoint(
        payload_model(**payload),
        db=object(),
        current_user=SimpleNamespace(company_id=9, organization_id=None),
    )

    assert response["data"]["statut"] == "BROUILLON"
    assert called["reference"] == payload["reference"]
    assert called["montant"] == payload["montant"]


def test_generic_payment_endpoint_accepts_frontend_json(monkeypatch):
    called = {}

    def fake_service(method, data, **kwargs):
        called["method"] = method
        called["data"] = data
        return {"statut": "BROUILLON"}

    monkeypatch.setattr(
        paiement_local.PaiementLocalService,
        "choisir_methode_paiement",
        fake_service,
    )

    payload = paiement_local.GenericPaymentRequest(
        methode="ORANGE_MONEY",
        donnees={
            "numero": "699123456",
            "montant": 50000,
            "reference": "PAY-GENERIC-1",
            "description": "Facture",
        },
    )
    route = next(route for route in paiement_local.router.routes if route.path == "/initier")
    assert route.dependant.body_params[0].type_ is paiement_local.GenericPaymentRequest

    response = paiement_local.initier_paiement(
        payload,
        db=object(),
        current_user=SimpleNamespace(company_id=9, organization_id=None),
    )
    assert response["success"] is True
    assert called["method"] == "ORANGE_MONEY"
    assert called["data"]["reference"] == "PAY-GENERIC-1"


def test_generic_payment_rejects_mismatched_or_incomplete_method_data():
    with pytest.raises(ValidationError):
        paiement_local.GenericPaymentRequest(
            methode="ORANGE_MONEY",
            donnees={"montant": 50000, "reference": "MISSING-PAYER"},
        )

    with pytest.raises(ValidationError):
        paiement_local.GenericPaymentRequest(
            methode="VIREMENT",
            donnees={
                "numero": "699123456",
                "montant": 50000,
                "reference": "WRONG-METHOD",
                "description": "Facture",
            },
        )


def test_payment_endpoints_reject_non_positive_amounts():
    with pytest.raises(ValidationError):
        paiement_local.OrangeMoneyRequest(
            numero="699123456",
            montant=0,
            reference="PAY-INVALID",
            description="Facture",
        )


def test_service_rejects_calls_without_a_tenant_scope():
    with pytest.raises(HTTPException) as exc_info:
        OrangeMoneyService.initier_paiement(
            db=None,
            numero_orange="699123456",
            montant=1000,
            reference="NO-TENANT",
            description="test",
        )
    assert getattr(exc_info.value, "status_code", None) == 403


def test_payment_references_are_idempotent_and_isolated_by_company(monkeypatch):
    engine = create_engine("sqlite:///:memory:")
    PaymentTransaction.__table__.create(engine)
    session = sessionmaker(bind=engine)()
    monkeypatch.setattr("app.services.paiement_local.provider_configured", lambda _prefix: False)

    try:
        first = OrangeMoneyService.initier_paiement(
            db=session,
            numero_orange="699123456",
            montant=1000,
            reference="TENANT-PAY-1",
            description="Invoice 1",
            company_id=10,
        )
        repeated = OrangeMoneyService.initier_paiement(
            db=session,
            numero_orange="699123456",
            montant=1000,
            reference="TENANT-PAY-1",
            description="Invoice 1",
            company_id=10,
        )
        assert first["statut"] == "BROUILLON"
        assert "avertissement" in repeated
        assert session.query(PaymentTransaction).count() == 1
        assert len(lister_paiements(session, 10, None)) == 1
        assert lister_paiements(session, 11, None) == []

        session.add(PaymentTransaction(
            company_id=10,
            provider="ORANGE_MONEY",
            reference="TENANT-PAY-1",
        ))
        with pytest.raises(IntegrityError):
            session.commit()
        session.rollback()

        with pytest.raises(HTTPException) as exc_info:
            OrangeMoneyService.verifier_paiement(
                session,
                "TENANT-PAY-1",
                company_id=11,
            )
        assert exc_info.value.status_code == 404
    finally:
        session.close()
        engine.dispose()


def test_bank_statement_rejects_accounts_not_bound_to_tenant(monkeypatch):
    monkeypatch.setattr(
        "app.services.paiement_local.call_provider",
        lambda *args, **kwargs: pytest.fail("Provider must not be called for an unbound account"),
    )
    with pytest.raises(HTTPException) as exc_info:
        BanqueLocaleService.get_releve_compte(
            None,
            "BICEC",
            "CM001234999999",
            expected_account="CM001234567890",
        )
    assert exc_info.value.status_code == 403
