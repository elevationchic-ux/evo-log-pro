from app.models.tenant import Company
from app.models.tiers import Client, TiersType
from app.models.magasin import Article
from app.models.magasin import ArticleClient
from app.routers.v1.goods_declaration import _aggregate_dum_liquidations, _calculate_dum_liquidation


BL_BASE = "/api/v1/bill-of-loading"
DUM_BASE = "/api/v1/transport/goods-declarations"


def test_liquidation_multi_lignes_conserve_un_taux_par_article():
    rice_tax = _calculate_dum_liquidation(
        None, 1000, 600, "100630", 20, "HORS_ZONE", "Mise à la consommation")
    oil_tax = _calculate_dum_liquidation(
        None, 2000, 600, "151219", 10, "HORS_ZONE", "Mise à la consommation")

    combined = _aggregate_dum_liquidations([
        {"article_id": 1, "liquidation": rice_tax},
        {"article_id": 2, "liquidation": oil_tax},
    ])

    assert combined["source_taux"] == "multi_lignes"
    assert combined["marchandises"][0]["liquidation"]["taux_dd"] == 0.2
    assert combined["marchandises"][1]["liquidation"]["taux_dd"] == 0.1
    assert combined["total_a_liquider_xaf"] == round(
        rice_tax["total_a_liquider_xaf"] + oil_tax["total_a_liquider_xaf"], 2)


def _seed(client, db):
    company = Company(code="BL-AUDIT", nom="Societe BL Audit")
    db.add(company)
    db.flush()
    importer = Client(
        company_id=company.id,
        code="CLI-BL-001",
        type=TiersType.CLIENT,
        name="Importateur B/L",
    )
    article = Article(
        company_id=company.id,
        code="RIZ-10",
        designation="Riz chinois 10 percent broken",
        hs_code="100630",
        is_active=True,
    )
    db.add_all([importer, article])
    db.commit()
    return company, importer, article


def test_association_article_client_est_persistee_et_contrainte(client, db):
    company, importer, article = _seed(client, db)
    other = Client(
        company_id=company.id,
        code="CLI-BL-OTHER",
        type=TiersType.CLIENT,
        name="Autre importateur",
    )
    db.add(other)
    db.commit()
    link = ArticleClient(
        company_id=company.id,
        article_id=article.id,
        client_id=importer.id,
        is_active=True,
    )
    db.add(link)
    db.commit()

    base = {
        "numero_connaisse": "BL-ASSOCIATION",
        "navire": "MV ASSOCIATION",
        "port_chargement": "ORIGINE",
        "port_dechargement": "DOUALA",
        "agent": "TRANSITAIRE TEST",
        "importateur": importer.name,
        "article_id": article.id,
        "poids_brut_tonnes": 1,
        "valeur_caf": 100,
        "devise": "USD",
    }
    allowed = client.post(BL_BASE + "/", json={
        **base,
        "client_id": importer.id,
    })
    assert allowed.status_code == 201

    rejected = client.post(BL_BASE + "/", json={
        **base,
        "numero_connaisse": "BL-ASSOCIATION-OTHER",
        "client_id": other.id,
        "importateur": other.name,
    })
    assert rejected.status_code == 400
    assert "associee" in rejected.json()["detail"]


def test_bsc_exige_client_et_article_reels(client, db):
    company, importer, article = _seed(client, db)
    base = {
        "numero_connaisse": "BL-AUDIT-001",
        "navire": "MV AUDIT",
        "port_chargement": "DALIAN",
        "port_dechargement": "DOUALA",
        "agent": "TRANSITAIRE TEST",
        "importateur": importer.name,
        "poids_brut_tonnes": 1000,
        "valeur_caf": 50000,
        "devise": "USD",
    }

    missing_article = client.post(BL_BASE + "/", json={
        **base,
        "client_id": importer.id,
    })
    assert missing_article.status_code == 400
    assert "code article" in missing_article.json()["detail"]

    missing_client = client.post(BL_BASE + "/", json={
        **base,
        "article_id": article.id,
    })
    assert missing_client.status_code == 400
    assert "client" in missing_client.json()["detail"]

    wrong_tenant_article = dict(base)
    wrong_tenant_article.update({
        "client_id": importer.id,
        "article_id": 999999,
    })
    not_found = client.post(BL_BASE + "/", json=wrong_tenant_article)
    assert not_found.status_code == 400




def test_bsc_ne_peut_pas_etre_valide_sans_reference_cncc(client, db):
    _, importer, article = _seed(client, db)
    created = client.post(BL_BASE + "/", json={
        "numero_connaisse": "BL-AUDIT-VISA",
        "navire": "MV AUDIT",
        "port_chargement": "DALIAN",
        "port_dechargement": "DOUALA",
        "agent": "TRANSITAIRE TEST",
        "importateur": importer.name,
        "client_id": importer.id,
        "article_id": article.id,
    })
    assert created.status_code == 201, created.text
    bsc_id = created.json()["bsc_id"]

    missing_reference = client.post(f"{BL_BASE}/{bsc_id}/validate")
    assert missing_reference.status_code == 400

    direct_status = client.put(f"{BL_BASE}/{bsc_id}", json={"statut": "valide"})
    assert direct_status.status_code == 400


def test_bsc_et_dum_referencent_meme_client_et_article(client, db):
    company, importer, article = _seed(client, db)

    created_bl = client.post(BL_BASE + "/", json={
        "numero_connaisse": "BL-AUDIT-002",
        "navire": "MV AUDIT",
        "port_chargement": "DALIAN",
        "port_dechargement": "DOUALA",
        "agent": "TRANSITAIRE TEST",
        "importateur": importer.name,
        "poids_brut_tonnes": 1000,
        "nombre_colis": 20000,
        "poids_net_tonnes": 1000,
        "valeur_caf": 50000,
        "devise": "USD",
        "client_id": importer.id,
        "article_id": article.id,
        "marchandise": article.designation,
        "nomenclature": article.hs_code,
    })
    assert created_bl.status_code == 201, created_bl.text
    bl_id = created_bl.json()["bsc_id"]

    detail = client.get(f"{BL_BASE}/{bl_id}")
    assert detail.status_code == 200
    assert detail.json()["client_id"] == importer.id
    assert detail.json()["article_id"] == article.id
    assert detail.json()["marchandise"] == "Riz chinois 10 percent broken"
    assert detail.json()["nomenclature"] == "100630"
    assert detail.json()["montant_frais_bsc"] is None
    cleared_links = client.put(f"{BL_BASE}/{bl_id}", json={
        "client_id": None,
        "article_id": None,
    })
    assert cleared_links.status_code == 400

    created_dum = client.post(DUM_BASE + "/", json={
        "numero_connaisse": "BL-AUDIT-002",
        "client_id": importer.id,
        "article_id": article.id,
        "declarant": "Declarant Test",
        "importateur": importer.name,
        "marchandise": article.designation,
        "bureau_douane": "Bureau de test",
        "origine": "HORS_ZONE",
        "taux_dd": 20,
        "nomenclature": article.hs_code,
        "valeur_caf": 50000,
        "devise": "USD",
        "taux_change": 600,
    })
    assert created_dum.status_code == 201, created_dum.text
    dum_id = created_dum.json()["id"]

    dum_detail = client.get(f"{DUM_BASE}/{dum_id}")
    assert dum_detail.status_code == 200
    assert dum_detail.json()["numero_connaisse"] == "BL-AUDIT-002"
    assert dum_detail.json()["client_id"] == importer.id
    assert dum_detail.json()["article_id"] == article.id


def test_dum_refuse_une_valeur_caf_absente(client, db):
    _, importer, article = _seed(client, db)
    rejected = client.post(DUM_BASE + "/", json={
        "client_id": importer.id,
        "article_id": article.id,
        "declarant": "Declarant Test",
        "importateur": importer.name,
        "marchandise": article.designation,
        "bureau_douane": "Bureau de test",
        "origine": "HORS_ZONE",
        "taux_dd": 20,
        "taux_change": 600,
        "valeur_fob": 1000,
    })

    assert rejected.status_code == 400
    assert "valeur_caf" in rejected.json()["detail"]


def test_bsc_et_dum_conservent_plusieurs_articles_et_liquidations(client, db):
    _, importer, rice = _seed(client, db)
    oil = Article(
        company_id=importer.company_id,
        code="HUILE-1L",
        designation="Huile alimentaire",
        hs_code="151219",
        is_active=True,
    )
    db.add(oil)
    db.commit()

    bl = client.post(BL_BASE + "/", json={
        "numero_connaisse": "BL-MULTI-001",
        "navire": "MV MULTI",
        "port_chargement": "ORIGINE",
        "port_dechargement": "DOUALA",
        "agent": "TRANSITAIRE TEST",
        "importateur": importer.name,
        "client_id": importer.id,
        "marchandises": [
            {"article_id": rice.id, "nombre_colis": 10, "poids_brut_tonnes": 1, "valeur_caf": 1000},
            {"article_id": oil.id, "nombre_colis": 20, "poids_brut_tonnes": 2, "valeur_caf": 2000},
        ],
    })
    assert bl.status_code == 201, bl.text
    bl_detail = client.get(f"{BL_BASE}/{bl.json()['bsc_id']}")
    assert len(bl_detail.json()["marchandises"]) == 2
    assert bl_detail.json()["nombre_colis"] == 30
    assert bl_detail.json()["poids_brut_tonnes"] == 3
    assert bl_detail.json()["valeur_caf"] == 3000

    dum = client.post(DUM_BASE + "/", json={
        "numero_connaisse": "BL-MULTI-001",
        "client_id": importer.id,
        "declarant": "Declarant Test",
        "importateur": importer.name,
        "bureau_douane": "Bureau de test",
        "taux_change": 600,
        "origine": "HORS_ZONE",
        "marchandises": [
            {"article_id": rice.id, "valeur_caf": 1000, "taux_dd": 20},
            {"article_id": oil.id, "valeur_caf": 2000, "taux_dd": 10},
        ],
    })
    assert dum.status_code == 201, dum.text
    dum_detail = client.get(f"{DUM_BASE}/{dum.json()['id']}")
    assert len(dum_detail.json()["marchandises"]) == 2
    assert len(dum_detail.json()["liquidation"]["marchandises"]) == 2
    assert dum_detail.json()["valeur_caf"] == 3000
    assert dum_detail.json()["liquidation"]["source_taux"] == "multi_lignes"
