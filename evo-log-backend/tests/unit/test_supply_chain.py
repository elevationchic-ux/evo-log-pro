"""Supply chain : pipeline/KPIs/flux sur donnees reelles + CRUD des
commandes fournisseur manuelles (prix jamais invente)."""
import time
from datetime import date, timedelta
from unittest.mock import patch

import pytest

from app.models.tiers import Client, Fournisseur
from app.models.magasin import Stock
from app.models.magasin_avance import CommandeFournisseur
from app.models.tenant import Company
from app.models.customer_service import Nantissement
from app.models.user import User
from app.core.tenant_context import clear_current_tenant, set_current_tenant
from app.core.permission_catalog import ROLE_GRANTS
from app.core.permissions import has_perm
from app.services.supply_chain_service import (
    SupplyChainError, pipeline, kpis, flux,
    lister_commandes, creer_commande, approuver_commande,
    refuser_commande, annuler_commande,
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


def _acteur(db, tag):
    user = User(
        username=f"sc-{tag}-{_ts()}",
        email=f"sc-{tag}-{_ts()}@test.cm",
        hashed_password="x",
        is_active=True,
    )
    db.add(user)
    db.commit()
    return user


def test_pipeline_et_kpis_reels(db):
    f = _fournisseur(db)
    s = _stock(db)
    creer_commande(db, fournisseur_id=f.id,
                   lignes=[{"stock_id": s.id, "quantite_commandee": 10}])

    p = pipeline(db)
    assert p["achats"]["commandes_fournisseur"].get(
        "en_attente_approbation", 0) >= 1
    assert p["stock"]["lignes_actives"] >= 1
    assert p["stock"]["valeur_stock_xaf"] > 0

    k = kpis(db)
    # La valeur stock est calculee, pas codee en dur.
    assert k["valeur_stock_xaf"] > 0
    assert k["commandes_fournisseur_en_retard"] >= 0


def test_pipeline_et_flux_incluent_nantissements_bgf(db):
    client = Client(code=f"CLI-SC-N-{_ts()}", name="Client nantissement")
    db.add(client)
    db.commit()
    nantissement = Nantissement(
        company_id=client.company_id,
        reference=f"NAN-SC-{_ts()}",
        client_id=client.id,
        code_article="MATIERE-BGF",
        quantite_nantie=30,
        unite="tonnes",
        financier="BGF",
        statut="actif",
    )
    db.add(nantissement)
    db.commit()

    p = pipeline(db, inclure_nantissements=True)
    assert p["stock"]["nantissements_actifs"] == 1
    assert "nantissements_actifs" not in pipeline(db)["stock"]
    events = flux(
        db, client_id=client.id, jours=365, inclure_nantissements=True)
    assert any(e["type"] == "nantissement" for e in events)
    assert not any(e["type"] == "nantissement" for e in flux(db, jours=365))

    nantissement.statut = "leve"
    db.commit()
    assert pipeline(db, inclure_nantissements=True)["stock"]["nantissements_actifs"] == 0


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


def test_commande_prix_negatif_refusee(db):
    f = _fournisseur(db, "negative")
    s = _stock(db, "negative", prix=1000)
    with pytest.raises(SupplyChainError, match="prix unitaire"):
        creer_commande(
            db, fournisseur_id=f.id,
            lignes=[{
                "stock_id": s.id,
                "quantite_commandee": 2,
                "prix_unitaire": -10,
            }],
        )
    assert lister_commandes(db, fournisseur_id=f.id) == []


def test_commande_refuse_fournisseur_non_approuve_stock_inactif_et_doublon(db):
    fournisseur = _fournisseur(db, "disabled")
    stock = _stock(db, "disabled")

    fournisseur.approved = False
    db.commit()
    with pytest.raises(SupplyChainError, match="actif et approuvé"):
        creer_commande(
            db, fournisseur_id=fournisseur.id,
            lignes=[{"stock_id": stock.id, "quantite_commandee": 1}],
        )

    fournisseur.approved = True
    stock.is_active = False
    db.commit()
    with pytest.raises(SupplyChainError, match="inactif"):
        creer_commande(
            db, fournisseur_id=fournisseur.id,
            lignes=[{"stock_id": stock.id, "quantite_commandee": 1}],
        )

    stock.is_active = True
    db.commit()
    with pytest.raises(SupplyChainError, match="figure déjà"):
        creer_commande(
            db, fournisseur_id=fournisseur.id,
            lignes=[
                {"stock_id": stock.id, "quantite_commandee": 1},
                {"stock_id": stock.id, "quantite_commandee": 2},
            ],
        )
    assert lister_commandes(db, fournisseur_id=fournisseur.id) == []


def test_commande_creee_et_annulee(db):
    f = _fournisseur(db, "cy")
    s = _stock(db, "cy", prix=2500)
    out = creer_commande(
        db, fournisseur_id=f.id,
        lignes=[{"stock_id": s.id, "quantite_commandee": 4}],
        date_livraison_prevue=date.today() + timedelta(days=7),
        notes="test")
    assert out["statut"] == "en_attente_approbation"
    assert out["montant_total"] == 10000.0
    assert out["lignes"][0]["prix_unitaire"] == 2500.0
    assert out["numero_commande"].startswith("CMD-")

    a = annuler_commande(db, out["id"], motif="besoin annulé")
    assert a["statut"] == "annule"
    # Une commande annulee ne peut plus l'etre.
    with pytest.raises(SupplyChainError, match="annulée"):
        annuler_commande(db, out["id"])


def test_commande_exige_approbateur_distinct_et_decision_tracee(db):
    fournisseur = _fournisseur(db, "approval")
    stock = _stock(db, "approval")
    createur = _acteur(db, "creator")
    approbateur = _acteur(db, "approver")
    refuseur = _acteur(db, "rejector")

    commande = creer_commande(
        db, fournisseur_id=fournisseur.id,
        lignes=[{"stock_id": stock.id, "quantite_commandee": 3}],
        user=createur,
    )
    with pytest.raises(SupplyChainError, match="créateur"):
        approuver_commande(db, commande["id"], approbateur=createur)

    approuvee = approuver_commande(
        db, commande["id"], approbateur=approbateur)
    assert approuvee["statut"] == "en_cours"
    saved = db.query(CommandeFournisseur).filter_by(id=commande["id"]).one()
    assert saved.approbateur == approbateur.id
    assert saved.date_approbation == date.today()
    with pytest.raises(SupplyChainError, match="attente d’approbation"):
        approuver_commande(db, commande["id"], approbateur=refuseur)

    commande_refusee = creer_commande(
        db, fournisseur_id=fournisseur.id,
        lignes=[{"stock_id": stock.id, "quantite_commandee": 1}],
        user=createur,
    )
    with pytest.raises(SupplyChainError, match="motif"):
        refuser_commande(
            db, commande_refusee["id"], approbateur=refuseur, motif="  ")
    refusee = refuser_commande(
        db, commande_refusee["id"], approbateur=refuseur,
        motif="Justificatif budgétaire absent")
    assert refusee["statut"] == "refuse"
    assert "Justificatif budgétaire absent" in refusee["notes"]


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


def test_references_commandes_uniques_entre_tenants(db):
    clear_current_tenant()
    alpha = Company(code=f"SC-A-{_ts()}", nom="Supply Alpha")
    beta = Company(code=f"SC-B-{_ts()}", nom="Supply Beta")
    db.add_all([alpha, beta])
    db.commit()

    try:
        with patch("app.services.supply_chain_service.date") as mock_date:
            mock_date.today.return_value = date(2026, 12, 29)
            set_current_tenant(alpha.id)
            fournisseur_alpha = _fournisseur(db, "alpha")
            stock_alpha = _stock(db, "alpha")
            commande_alpha = creer_commande(
                db, fournisseur_id=fournisseur_alpha.id,
                lignes=[{"stock_id": stock_alpha.id, "quantite_commandee": 1}],
            )

            set_current_tenant(beta.id)
            fournisseur_beta = _fournisseur(db, "beta")
            stock_beta = _stock(db, "beta")
            commande_beta = creer_commande(
                db, fournisseur_id=fournisseur_beta.id,
                lignes=[{"stock_id": stock_beta.id, "quantite_commandee": 1}],
            )

            set_current_tenant(alpha.id)
            with pytest.raises(SupplyChainError, match="Fournisseur"):
                creer_commande(
                    db, fournisseur_id=fournisseur_beta.id,
                    lignes=[{"stock_id": stock_beta.id, "quantite_commandee": 1}],
                )
            with pytest.raises(SupplyChainError, match="stock"):
                creer_commande(
                    db, fournisseur_id=fournisseur_alpha.id,
                    lignes=[{"stock_id": stock_beta.id, "quantite_commandee": 1}],
                )
    finally:
        clear_current_tenant()

    assert commande_alpha["numero_commande"] != commande_beta["numero_commande"]


def test_approbation_commande_refuse_inter_tenant(db):
    clear_current_tenant()
    alpha = Company(code=f"SC-APP-A-{_ts()}", nom="Appro Alpha")
    beta = Company(code=f"SC-APP-B-{_ts()}", nom="Appro Beta")
    db.add_all([alpha, beta])
    db.commit()

    try:
        set_current_tenant(alpha.id)
        fournisseur = _fournisseur(db, "approval-alpha")
        stock = _stock(db, "approval-alpha")
        createur = _acteur(db, "approval-alpha")
        commande = creer_commande(
            db,
            fournisseur_id=fournisseur.id,
            lignes=[{"stock_id": stock.id, "quantite_commandee": 1}],
            user=createur,
        )

        set_current_tenant(beta.id)
        approbateur = _acteur(db, "approval-beta")
        approbateur.company_id = beta.id
        db.commit()
        with pytest.raises(SupplyChainError, match="introuvable"):
            approuver_commande(db, commande["id"], approbateur=approbateur)
    finally:
        clear_current_tenant()


def test_supply_chain_permissions_match_warehouse_and_customer_service_roles():
    grants = {
        name: codes for name, _, _, codes in ROLE_GRANTS
    }
    assert has_perm(grants["CHEF_MAGASIN"], "supply_chain.commandes.create")
    assert has_perm(grants["CHEF_MAGASIN"], "supply_chain.pilotage.read")
    assert not has_perm(grants["MAGASINIER"], "supply_chain.commandes.create")
    assert has_perm(grants["RESPONSABLE_COMMERCIAL"], "supply_chain.commandes.create")
    assert has_perm(grants["RESPONSABLE_COMMERCIAL"], "fournisseurs.referentiel.read")
    assert has_perm(grants["RESPONSABLE_COMMERCIAL"], "magasin.stock.read")
    assert has_perm(grants["DIRECTEUR_FINANCIER"], "supply_chain.commandes.read")
    assert has_perm(grants["DIRECTEUR_FINANCIER"], "achats.commande.approve")
    assert not has_perm(grants["CHEF_MAGASIN"], "achats.commande.approve")
