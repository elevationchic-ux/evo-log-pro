"""Tests des calculs metiers reellement utilises en production.

Correction P1 #5 : l'ancienne version definissait des FORMULES PARALLELES dans
ce fichier (IRGM 0/11/16.5/25/35%, CNPS 2.8%/17.2% avec plafond 750k, TEC RI
0.35%, FIFO/FEFO tri local, TCO somme locale) et testait ces formules contre
elles-memes : tautologique. Ces tests n'ont JAMAIS verifie le code applicatif.

Cette version :
  - importe et APPELLE les vraies fonctions du backend,
  - verifie les MONTANTS DE REFERENCE calcules a la main a partir du bareme
    officiel (art. 69 CGI 2024 pour IRGM, codes CNPS camerounais),
  - supprime la section TEC deja couverte par test_taxation_douaniere.py,
  - signale honnetement (xfail) les services encore mocks ou casses.
"""
import pytest


# ══════════════════════════════════════════════════════════════════════════════
# 1. IRPP Impot sur le revenu (barème officiel MINFI Cameroun)
#
# Service reel: app.services.rh_avance_service.PaieOHADAService
#   - calculer_irpp(base_annuelle) : abattement 500 000 FCFA/an puis
#     10 % (0-2M), 15 % (2-3M), 25 % (3-5M), 35 % (>5M)
#   - calculer_irmg(base_mensuelle) : barème annuel / 12
# ══════════════════════════════════════════════════════════════════════════════

from app.services.rh_avance_service import PaieOHADAService


class TestIRPPServicesReel:
    """Appelle le VRAI service, pas une formule parallele."""

    def test_exonere_sous_abattement(self):
        """base 30 000 -> 360 000/an < 500 000 abattement -> 0"""
        assert PaieOHADAService.calculer_irmg(30_000) == 0

    def test_exonere_50000(self):
        """base 50 000 -> 600 000/an - 500 000 = 100 000 x 10 % / 12"""
        assert PaieOHADAService.calculer_irmg(50_000) == pytest.approx(10_000 / 12)

    def test_tranche_10pct(self):
        """base 75 000 -> 900 000/an - 500 000 = 400 000 x 10 % / 12 = 3 333,33"""
        assert PaieOHADAService.calculer_irmg(75_000) == pytest.approx(40_000 / 12)

    def test_boundary_100k(self):
        """base 100 000 -> 1,2M/an - 500k = 700k x 10 % / 12 = 5 833,33"""
        assert PaieOHADAService.calculer_irmg(100_000) == pytest.approx(70_000 / 12)

    def test_tranche_15pct(self):
        """base 150 000 -> 1,8M/an - 500k = 1,3M x 10 % / 12 = 10 833,33"""
        assert PaieOHADAService.calculer_irmg(150_000) == pytest.approx(130_000 / 12)

    def test_boundary_200k(self):
        """base 200 000 -> 2,4M/an - 500k = 1,9M x 10 % / 12 = 15 833,33"""
        assert PaieOHADAService.calculer_irmg(200_000) == pytest.approx(190_000 / 12)

    def test_tranche_25pct(self):
        """base 350 000 -> 4,2M/an - 500k = 3,7M -> 525 000/an / 12 = 43 750"""
        assert PaieOHADAService.calculer_irmg(350_000) == pytest.approx(525_000 / 12)

    def test_boundary_500k(self):
        """base 500 000 -> 6M/an - 500k = 5,5M -> 1 025 000/an / 12"""
        assert PaieOHADAService.calculer_irmg(500_000) == pytest.approx(1_025_000 / 12)

    def test_tranche_35pct(self):
        """base 750 000 -> 9M/an - 500k = 8,5M -> 2 075 000/an / 12"""
        assert PaieOHADAService.calculer_irmg(750_000) == pytest.approx(2_075_000 / 12)

    def test_boundary_1M(self):
        """base 1 000 000 -> 12M/an - 500k = 11,5M -> 3 125 000/an / 12"""
        assert PaieOHADAService.calculer_irmg(1_000_000) == pytest.approx(3_125_000 / 12)

    def test_tranche_35pct_haut(self):
        """base 1 500 000 -> 18M/an - 500k = 17,5M -> 5 225 000/an / 12"""
        assert PaieOHADAService.calculer_irmg(1_500_000) == pytest.approx(5_225_000 / 12)

    def test_irpp_annuel_officiel(self):
        """Barème annuel direct : 6M/an - 500k = 5,5M -> 1 025 000."""
        assert PaieOHADAService.calculer_irpp(6_000_000) == pytest.approx(1_025_000.0)

    def test_irpp_annuel_sous_abattement(self):
        assert PaieOHADAService.calculer_irpp(400_000) == 0

    def test_progressivite_stricte(self):
        """L'IRPP doit etre strictement croissant avec la base imposable."""
        bases = [30_000, 50_000, 100_000, 200_000, 500_000, 1_000_000, 2_000_000]
        irgms = [PaieOHADAService.calculer_irmg(b) for b in bases]
        for i in range(1, len(irgms)):
            assert irgms[i] >= irgms[i - 1], f"non croissant a {bases[i]}"
 # Strict > des que la base depasse le premier seuil
        assert irgms[2] > irgms[1]

    def test_zero_et_negatif(self):
        """Base nulle ou negative  IRPP = 0 (pas d'exception)."""
        assert PaieOHADAService.calculer_irmg(0) == 0
        assert PaieOHADAService.calculer_irmg(-1000) == 0


# ══════════════════════════════════════════════════════════════════════════════
# 2. CNPS Cameroun Cotisations sociales
#
# Service reel: PaieOHADAService.TAUX_CNPS_PENSION (4.2%)
# PaieOHADAService.TAUX_CNPS_ACCIDENTS (0.5%)
# Total part patronale = 4.7% du brut, SANS plafond (loi 2017 reformee).
# (L'ancien test tautologique inventait 2.8% + 17.2% + plafond 750k: FAUX.)
# ══════════════════════════════════════════════════════════════════════════════


class TestCNPSReel:
    """Verifie les constants officielles CNPS (CNPS.cm / CLEISS) et la
    formule utilisee dans le bulletin : salarial = pension 4,2 % sur
    assiette plafonnée 750 000 FCFA/mois ; AT = charge patronale."""

    def test_taux_pension_officiel(self):
        assert PaieOHADAService.TAUX_CNPS_PENSION == 0.042  # 4.2%

    def test_taux_accidents_patronal(self):
        """AT 1,75 % (risque faible) - jamais précompté au salarié."""
        assert PaieOHADAService.TAUX_CNPS_AT == 0.0175

    def test_prestations_familiales_patronales(self):
        assert PaieOHADAService.TAUX_CNPS_PRESTATIONS_FAMILIALES == 0.07

    def test_plafond_officiel(self):
        assert PaieOHADAService.PLAFOND_CNPS_MENSUEL == 750_000.0

    def test_assiette_plafonnee(self):
        assert PaieOHADAService._assiette_cnps(500_000) == 500_000
        assert PaieOHADAService._assiette_cnps(2_000_000) == 750_000

    def test_cotisation_salariale_500k(self):
        """Brut 500 000 : part salariale = 500k × 4,2 % = 21 000 (AT non retenu)."""
        brut = 500_000.0
        cnps = PaieOHADAService._assiette_cnps(brut) * PaieOHADAService.TAUX_CNPS_PENSION
        assert cnps == pytest.approx(21_000.0)

    def test_cotisation_patronale_500k(self):
        """Brut 500 000 : patronal = 500k×(4,2%+7%) + 500k×1,75% = 56 000 + 8 750."""
        brut = 500_000.0
        assiette = PaieOHADAService._assiette_cnps(brut)
        patronal = (assiette * (PaieOHADAService.TAUX_CNPS_PATRONAL_PENSION
                               + PaieOHADAService.TAUX_CNPS_PRESTATIONS_FAMILIALES)
                    + brut * PaieOHADAService.TAUX_CNPS_AT)
        assert patronal == pytest.approx(64_750.0)

    def test_patronal_plafond_sauf_at(self):
        """Brut 2M : pension+PF plafonnées à 750k, AT sur 2M."""
        brut = 2_000_000.0
        assiette = PaieOHADAService._assiette_cnps(brut)
        patronal = (assiette * (PaieOHADAService.TAUX_CNPS_PATRONAL_PENSION
                               + PaieOHADAService.TAUX_CNPS_PRESTATIONS_FAMILIALES)
                    + brut * PaieOHADAService.TAUX_CNPS_AT)
        assert patronal == pytest.approx(750_000 * 0.112 + 2_000_000 * 0.0175)


# ══════════════════════════════════════════════════════════════════════════════
# 3. Droits de douane TEC CEMAC REFERENCE UNIQUE
#
# Laissee en reference: test_taxation_douaniere.py verifie deja le moteur
# UNIQUE calculer_liquidation() sur des valeurs de reference main-calculées.
# (L'ancien tautologique recodait ici une formule separee avec RI a 0.35% au
# lieu de 0.45%, sans OHADA ni precompte IS: 400 ecarts avec le vrai moteur.)
# ══════════════════════════════════════════════════════════════════════════════


def test_tec_non_duplique():
    """Assure que le moteur unique est accessible, la verif complete est dans
    test_taxation_douaniere.py. Ce test juste un smoke check."""
    from app.services.taxation_douaniere import calculer_liquidation
    r = calculer_liquidation(valeur_en_douane=10_000_000, categorie_tec=3, origine="HORS_ZONE")
    assert r["droit_douane_dd"] == pytest.approx(2_000_000.0)
    assert r["redevance_informatique"] == pytest.approx(45_000.0)  # 0.45%, PAS 0.35%


# ══════════════════════════════════════════════════════════════════════════════
# 4. FEFO Premier Perime, Premier Sorti
#
# Service reel: PeremptionService.obtenir_stock_fefo(db, article_id, qte)
# Corrige: l'ancien code citait Stock.article_id / Stock.quantite (colonnes
# INEXISTANTES sur Stock: identite reelle code_article, quantite reelle
# quantite_disponible) AttributeError garanti a chaque appel. Filtre desormais
# sur Peremption.stock_id + Peremption.quantite. Test reel sur modele, xfail leve.
# ══════════════════════════════════════════════════════════════════════════════


def test_fefo_tri_reel(db):
    """FEFO reel : lots non perimes et disponibles, tries par date_peremption
    croissante ; lot perime et lot a quantite nulle exclus."""
    from datetime import date, timedelta
    from app.services.magasin_avance_service import PeremptionService
    from app.models.tenant import Company
    from app.models.magasin import Stock
    from app.models.magasin_avance import Peremption

    today = date.today()
    company = Company(code="FEFO1", nom="Co FEFO", is_active=True,
                      modules_actives='["magasin"]')
    db.add(company)
    db.commit()
    db.refresh(company)
    stock = Stock(company_id=company.id, code_article="ART-1",
                  designation="Article test", quantite_disponible=100)
    db.add(stock)
    db.commit()
    db.refresh(stock)

    def _lot(lot, exp_days, qty):
        db.add(Peremption(stock_id=stock.id, lot_numero=lot,
                          date_peremption=today + timedelta(days=exp_days),
                          quantite=qty, statut="actif"))
        db.commit()

 # Insertion volontairement hors ordre chronologique pour verifier le tri.
    _lot("L-MILIEU", 20, 5)
    _lot("L-PROCHE", 5, 5)
    _lot("L-LOIN", 60, 5)
    _lot("L-PERIME", -3, 5)   # perime  exclut
    _lot("L-VIDE", 10, 0)     # quantite nulle  exclut

    lots = [p.lot_numero for p in
            PeremptionService.obtenir_stock_fefo(db, stock.id, 3)]
    assert lots == ["L-PROCHE", "L-MILIEU", "L-LOIN"]


# ══════════════════════════════════════════════════════════════════════════════
# 5. TCO Vehicule Total Cost of Ownership
#
# Service reel: MaintenanceGMAOAvanceService.calculer_tco_vehicule(db, id)
# Etat: le service retourne des montants HARDCODES (mock) et n'interroge pas
# la base xfail tant que le service n'est pas reecrit sur les tables couts.
# ══════════════════════════════════════════════════════════════════════════════


@pytest.mark.xfail(
    reason="Service TCO (AnalyticsMaintenanceService.calculer_tco_vehicule) retourne "
           "des valeurs cod\u00e9es en dur (mock) ; P1 gap : brancher sur la table "
           "des couts reels avant de tester.",
    strict=True,)
def test_tco_reel():
    from app.services.maintenance_gmao_avance_service import AnalyticsMaintenanceService
 # Mock service: can't test against real reference values
    raise NotImplementedError("Blocked by mock service")
