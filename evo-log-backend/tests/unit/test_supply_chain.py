"""Supply chain : pipeline/KPIs/flux sur donnees reelles + CRUD des
commandes fournisseur manuelles (prix jamais invente)."""
import time
from datetime import date, timedelta

import pytest

from app.models.tiers import Client, Fournisseur
from app.models.magasin import Stock
from app.models.magasin_avance import CommandeFournisseur
from app.services.supply_chain_service import (
    SupplyChainError, pipeline, kpis, flux,
    lister_commandes, creer_commande, annuler_commande,
)


def _ts():
    return int(time.time() * 1_000_000) % 100_000_000


def _fournisseur(db, tag="f"):
    f = Fournisseur(code=f"FRN-SC-{_ts()}-{tag}", name=f"Fournisseur {tag}",
                    type="fournisseur")
    db.add(f)
    db.commit()
    return f


def _stock(db, tag="s", prix=1000):
    s = Stock(code_article=f"SC-{_ts()}-{tag}", designation=f"Article {tag}",
              quantite_disponible=50, prix_unitaire=prix, is_active=True)
    db.add(s)
    db.commit()
    return s


def test_pipeline_et_kpis_reels(db):
    f = _fournisseur(db)
    s = _stock(db)
    creer_commande(db, fournisseur_id=f.id,
                   lignes=[{"stock_id": s.id, "quantite_commandee": 10}])

    p = pipeline(db)
    assert p["achats"]["commandes_fournisseur"].get("en_cours", 0) >= 1
    assert p["stock"]["lignes_actives"] >= 1
    assert p["stock"]["valeur_stock_xaf"] > 0

    k = kpis(db)
    # La valeur stock est calculee, pas codee en dur.
    assert k["valeur_stock_xaf"] > 0
    assert k["commandes_fournisseur_en_retard"] >= 0


def test_commande_sans_prix_refusee(db):
    """Zero-Mock : une ligne sans prix (ni fourni ni fiche stock) refuse
    la commande entiere plutot que d'inventer un montant."""
    f = _fournisseur(db, "np")
    s = _stock(db, "np", prix=None)
    with pytest.raises(SupplyChainError, match="prix"):
        creer_commande(db, fournisseur_id=f.id,
                       lignes=[{"stock_id": s.id, "quantite_commandee": 5}])
    # Rien n'a ete persiste.
    assert lister_commandes(db, fournisseur_id=f.id) == []


def test_commande_creee_et_annulee(db):
    f = _fournisseur(db, "cy")
    s = _stock(db, "cy", prix=2500)
    out = creer_commande(
        db, fournisseur_id=f.id,
        lignes=[{"stock_id": s.id, "quantite_commandee": 4}],
        date_livraison_prevue=date.today() + timedelta(days=7),
        notes="test")
    assert out["statut"] == "en_cours"
    assert out["montant_total"] == 10000.0
    assert out["lignes"][0]["prix_unitaire"] == 2500.0
    assert out["numero_commande"].startswith("CMD-")

    a = annuler_commande(db, out["id"], motif="fournisseur en rupture")
    assert a["statut"] == "annule"
    # Une commande annulee ne peut plus l'etre.
    with pytest.raises(SupplyChainError, match="en_cours"):
        annuler_commande(db, out["id"])


def test_commande_stock_inconnu_refuse(db):
    f = _fournisseur(db, "si")
    with pytest.raises(SupplyChainError, match="stock"):
        creer_commande(db, fournisseur_id=f.id,
                       lignes=[{"stock_id": 99999999, "quantite_commandee": 1}])


def test_flux_unifie_et_scope(db):
    c = Client(code=f"CLI-SC-{_ts()}", name="Client flux")
    db.add(c)
    db.commit()
    f = _fournisseur(db, "fl")
    s = _stock(db, "fl")
    creer_commande(db, fournisseur_id=f.id,
                   lignes=[{"stock_id": s.id, "quantite_commandee": 2}])

    tout = flux(db, jours=365)
    types = {i["type"] for i in tout}
    assert "commande_fournisseur" in types

    scope = flux(db, fournisseur_id=f.id, jours=365)
    assert all(i.get("fournisseur_id") in (None, f.id) for i in scope)
    assert any(i["type"] == "commande_fournisseur" for i in scope)
