"""Tests des derniers services livres : valorisation/FEFO, ecriture
d'ecarts d'inventaire, recapitulatif annuel de paie."""
from datetime import date, timedelta
from decimal import Decimal

import pytest

from app.models.finance_ohada import (
    PlanComptableOHADA, JournalAuxiliaire, ExerciceComptable,
    GrandLivreLigne, TypeCompte, TypeJournal,)
from app.models.magasin import Stock
from app.models.magasin_avance import InventaireTournant, LigneInventaire, Peremption
from app.models.rh import Salaire
from app.models.user import User
from app.services.stock_valuation_service import StockValuationService
from app.services.inventaire_ecriture_service import InventaireEcritureService
from app.services.rh_avance_service import PaieOHADAService
from app.models.tenant import Company
from app.models.tiers import Client, TiersType
from app.models.user import User
from app.models.new_k_modules import CotationDevis
from app.models.chat import EnterpriseChatMessage
from app.models.advanced_crud import TenantAPIKey
from app.models.comptabilite_deep import BudgetControl
from app.services.b2b_service import DevisService, ChatSupportService, B2BAPIService
from app.services.finance_avance_service import BudgetPrevisionsService


def test_b2b_services_persistent_des_donnees_reelles(db):
    company = Company(code="B2B-AUDIT", nom="Societe B2B Audit")
    db.add(company)
    db.flush()
    client = Client(
        company_id=company.id,
        code="CLI-B2B-AUDIT",
        type=TiersType.CLIENT,
        name="Client B2B Reel",
    )
    user = User(
        company_id=company.id,
        username="b2b-audit-user",
        email="b2b-audit@example.cm",
        full_name="Utilisateur B2B",
        hashed_password="not-used",
        is_active=True,
    )
    db.add_all([client, user])
    db.flush()

    quote = DevisService.creer_devis(
        db, company.id, "DEV-B2B-AUDIT", client.id, 1250000.0, date(2026, 12, 31))
    assert quote.id is not None
    assert float(quote.montant_estime_xaf) == 1250000.0
    assert db.query(CotationDevis).filter(CotationDevis.reference == "DEV-B2B-AUDIT").count() == 1

    message = ChatSupportService.envoyer_message(
        db, company.id, user.id, "Demande de suivi reel")
    assert message.id is not None
    assert db.query(EnterpriseChatMessage).filter(
        EnterpriseChatMessage.content == "Demande de suivi reel").count() == 1

    key_result = B2BAPIService.generer_api_key(db, company.id)
    assert key_result["api_key"].startswith("b2b_")
    key_row = db.query(TenantAPIKey).filter(
        TenantAPIKey.company_id == company.id).first()
    assert key_row is not None
    assert key_row.key_hash != key_result["api_key"]


def test_tresorerie_ne_retourne_aucun_solde_invente(client, db):
    r = client.get("/api/v1/finance-avance/tresorerie/comptes")
    assert r.status_code == 200
    assert r.json() == []


def test_budget_service_persiste_et_calcule_depuis_budget_controls(db):
    company = Company(code="BUDGET-AUDIT", nom="Societe Budget Audit")
    db.add(company)
    db.flush()

    created = BudgetPrevisionsService.creer_budget_annuel(
        db, 2026, {"total": 4_000_000}, company.id)
    assert created["budget_total"] == 4_000_000

    row = db.query(BudgetControl).filter(
        BudgetControl.company_id == company.id,
        BudgetControl.exercice == 2026,
    ).first()
    assert row is not None
    row.consomme_xaf = 1_200_000
    row.engagement_xaf = 300_000
    db.commit()

    suivi = BudgetPrevisionsService.suivi_realise_vs_budget(
        db, 2026, "2026-12", company.id)
    assert suivi["budget"] == 4_000_000
    assert suivi["realise"] == 1_500_000
    assert suivi["ecart"] == 2_500_000
    assert suivi["taux_realisation"] == 37.5


# --------------------------------------------------------------------------- #
# Valorisation + FEFO
# --------------------------------------------------------------------------- #
@pytest.fixture
def stock(db):
    s = Stock(company_id=None, code_article="ART-001", designation="Huile moteur 15W40",
              quantite_disponible=100, quantite_reservee=0, prix_unitaire=Decimal("8500"),
              is_active=True)
    db.add(s)
    db.flush()
    return s


def test_valorisation_stock_reelle(db, stock):
    v = StockValuationService.valoriser_stock(db, stock.id)
    assert v["quantite"] == 100
    assert v["valorisation"] == 850_000


def test_allocation_fefo_trie_par_peremption(db, stock):
    for i, (lot, qte, date_p) in enumerate([
            ("LOT-B", 40, date.today() + timedelta(days=365)),
            ("LOT-A", 60, date.today() + timedelta(days=180))]):
        db.add(Peremption(stock_id=stock.id, lot_numero=lot, date_peremption=date_p,
                          quantite=qte, statut="actif"))
    db.commit()

    res = StockValuationService.allocation_fefo(db, stock.id, 50)

    assert res["quantite_couverte"] == 50
    assert res["quantite_non_couverte"] == 0
    assert res["lots"][0]["lot_numero"] == "LOT-A"   # peremption la plus proche d'abord
    assert res["lots"][0]["quantite_allouee"] == 50


def test_fefo_signale_le_non_couvert(db, stock):
    db.add(Peremption(stock_id=stock.id, lot_numero="LOT-A", quantite=10,
                      date_peremption=date.today() - timedelta(days=1), statut="actif"))
    db.commit()
    res = StockValuationService.allocation_fefo(db, stock.id, 50)
    assert res["quantite_couverte"] == 0
    assert res["quantite_non_couverte"] == 50


# --------------------------------------------------------------------------- #
# Ecriture comptable des ecarts d'inventaire
# --------------------------------------------------------------------------- #
@pytest.fixture
def referentiel_compta(db):
    def compte(numero, intitule, nature, classe):
        return PlanComptableOHADA(
            numero_compte=numero, intitule=intitule, type_compte=nature,
            classe=classe, sous_classe=0, compte_centralisateur=True,
            actif=True, date_creation=date(2020, 1, 1))
    stocks = compte("371", "Stocks de marchandises", TypeCompte.ACTIF, 3)
    variation = compte("6031", "Variation de stocks", TypeCompte.CHARGE, 6)
    db.add_all([stocks, variation])
    j = JournalAuxiliaire(code_journal="OD", nom_journal="Journal des operations diverses",
                          type_journal=TypeJournal.OD, statut="actif")
    db.add(j)
    ex = ExerciceComptable(numero_exercice="EX-2026", annee=2026,
                           date_debut=date(2026, 1, 1), date_fin=date(2026, 12, 31), statut="ouvert")
    db.add(ex)
    db.commit()
    return {"stocks": stocks, "variation": variation, "journal": j, "exercice": ex}


def _inventaire_avec_ecart(db, stock, ecart_val, suffixe="T1"):
    inv = InventaireTournant(numero_inventaire=f"INV-{suffixe}", entrepot_id=1,
                             date_debut=date(2026, 6, 1), statut="termine")
    db.add(inv)
    db.flush()
    db.add(LigneInventaire(inventaire_id=inv.id, stock_id=stock.id,
                           quantite_theorique=100, quantite_comptee=100 + ecart_val,
                           ecart=ecart_val, statut="compte"))
    db.commit()
    return inv


def test_ecriture_surplus_debite_stocks(db, stock, referentiel_compta):
    inv = _inventaire_avec_ecart(db, stock, 10)  # +10 x 8500 = +85 000
    res = InventaireEcritureService.generer_ecriture_ecarts(
        db, inv.id, date(2026, 6, 30), "371", "6031")

    assert res["sens"] == "surplus"
    assert res["montant"] == 85_000
    lignes = db.query(GrandLivreLigne).filter(
        GrandLivreLigne.periode == "2026-06").all()
    assert len(lignes) == 2
    debit = next(l for l in lignes if l.compte_id == referentiel_compta["stocks"].id)
    credit = next(l for l in lignes if l.compte_id == referentiel_compta["variation"].id)
    assert float(debit.debit) == 85_000 and float(credit.credit) == 85_000


def test_ecriture_depere_inverse_le_sens(db, stock, referentiel_compta):
    inv = _inventaire_avec_ecart(db, stock, -5)  # -5 x 8500 = -42 500
    res = InventaireEcritureService.generer_ecriture_ecarts(
        db, inv.id, date(2026, 6, 30), "371", "6031")

    assert res["sens"] == "dépérissement"
    assert res["montant"] == 42_500


def test_ecriture_idempotente_et_sans_ecart(db, stock, referentiel_compta):
    inv = _inventaire_avec_ecart(db, stock, 10)
    InventaireEcritureService.generer_ecriture_ecarts(
        db, inv.id, date(2026, 6, 30), "371", "6031")
    with pytest.raises(ValueError):
        InventaireEcritureService.generer_ecriture_ecarts(
            db, inv.id, date(2026, 6, 30), "371", "6031")

    inv2 = _inventaire_avec_ecart(db, stock, 0, suffixe="T2")
    with pytest.raises(ValueError):
        InventaireEcritureService.generer_ecriture_ecarts(
            db, inv2.id, date(2026, 6, 30), "371", "6031")


# --------------------------------------------------------------------------- #
# Recapitulatif annuel de paie
# --------------------------------------------------------------------------- #
def test_recapitulatif_annuel_cumule_et_patronal(db):
    employe = User(username="emp1", email="emp1@test.cm", hashed_password="x", is_active=True)
    db.add(employe)
    db.flush()
    for mois in (1, 2):
        db.add(Salaire(employe_id=employe.id, mois=mois, annee=2026,
                       salaire_brut=500000, salaire_net=400000,
                       deductions_cnps=23500, deductions_impot=30000,
                       periode_debut=date(2026, mois, 1), periode_fin=date(2026, mois, 28),
                       salaire_base=500000))
    db.commit()

    recap = PaieOHADAService.recapitulatif_annuel(db, 2026)

    assert len(recap) == 1
    l = recap[0]
    assert l["mois_payes"] == 2
    assert l["salaire_brut"] == 1_000_000
    assert l["salaire_net"] == 800_000
    assert l["cnps_salarial"] == 47_000
 # Barème patronal officiel par fiche (500k < plafond 750k) :
 # 500k×(4,2%+7%) + 500k×1,75% = 64 750/mois → 129 500 sur 2 mois.
    assert l["cnps_patronal"] == round(2 * (500_000 * 0.112 + 500_000 * 0.0175), 2)
    assert l["cout_total_employeur"] == l["salaire_brut"] + l["cnps_patronal"]
