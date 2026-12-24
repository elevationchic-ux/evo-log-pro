"""Portail B2B : le client declare lui-meme retraits et besoins transport.

Les demandes arrivent « bloquees »/« soumises » (proforma) : le service
client verifie la solvabilite avant de debloquer. Le portail ne doit
jamais permettre au client de se donner un statut avance.
"""
import time

from app.models.tiers import Client
from app.models.magasin import Article
from app.models.notifications import Notification
from app.models.customer_service import DemandeRetrait, DemandeTransport


def _ts():
    return int(time.time() * 1_000_000) % 100_000_000


def _client(db, tag="b2b"):
    c = Client(code=f"CLI-B2B-{_ts()}-{tag}", name=f"Client B2B {tag}")
    db.add(c)
    db.commit()
    return c


def _article(db, tag="riz"):
    a = Article(code=f"ART-B2B-{_ts()}-{tag}", designation="Riz 25 kg", poids_kg=25)
    db.add(a)
    db.commit()
    return a


def _compagnie(db, tag="co"):
    from app.models.tenant import Company
    co = Company(code=f"CO-B2B-{_ts()}-{tag}", nom=f"Societe {tag}")
    db.add(co)
    db.commit()
    return co


def _user_avec_role(db, company_id, role_name, tag="r"):
    from app.models.user import Role, User, user_roles
    role = db.query(Role).filter(Role.name == role_name).first()
    if role is None:
        role = Role(name=role_name, level=2, is_system=True)
        db.add(role)
        db.commit()
    u = User(username=f"b2bu-{tag}-{_ts()}", email=f"b2bu-{tag}-{_ts()}@test.cm",
             hashed_password="x", full_name=f"Role {tag}", is_active=True,
             company_id=company_id)
    db.add(u)
    db.commit()
    db.execute(user_roles.insert().values(user_id=u.id, role_id=role.id))
    db.commit()
    return u


def test_retrait_b2b_cree_bloquee_et_notifie(client, db):
    co = _compagnie(db)
    c = _client(db)
    c.company_id = co.id
    db.commit()
    a = _article(db)
    _user_avec_role(db, co.id, "CHEF_MAGASIN", "mag")
    _user_avec_role(db, co.id, "RESPONSABLE_COMMERCIAL", "cs")

    resp = client.post("/api/v1/b2b-portal/demandes-retrait", json={
        "client_id": c.id,
        "code_article": a.code,
        "quantite": 10,
        "unite": "sacs",
        "vehicules": [{"matricule": "LT-111-AA"}],
    })
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    assert data["statut"] == "bloquee"
    assert data["canal"] == "portail_b2b"
    assert data["article_id"] == a.id

    # Notifications multi-departements emises (in-app, jamais de faux succes).
    notifs = (
        db.query(Notification)
        .filter(Notification.categorie == "customer_service")
        .all()
    )
    assert len(notifs) >= 1

    # Le client ne peut pas se debloquer lui-meme : pas d'endpoint de
    # transition expose sur le portail, le statut reste bloque cote CS.
    row = db.query(DemandeRetrait).filter(DemandeRetrait.id == data["id"]).first()
    assert row.statut == "bloquee"


def test_retrait_b2b_code_article_inconnu_refuse(client, db):
    c = _client(db)
    resp = client.post("/api/v1/b2b-portal/demandes-retrait", json={
        "client_id": c.id,
        "code_article": f"INEXISTANT-{_ts()}",
        "quantite": 5,
    })
    assert resp.status_code == 400


def test_retrait_b2b_liste_scopee_au_client(client, db):
    c1 = _client(db, "un")
    c2 = _client(db, "deux")
    a = _article(db)
    for c in (c1, c2):
        r = client.post("/api/v1/b2b-portal/demandes-retrait", json={
            "client_id": c.id, "article_id": a.id, "quantite": 2,
        })
        assert r.status_code == 201, r.text

    r1 = client.get("/api/v1/b2b-portal/demandes-retrait",
                    params={"client_id": c1.id})
    assert r1.status_code == 200
    rows = r1.json()["data"]
    assert len(rows) == 1
    assert all(x["client_id"] == c1.id for x in rows)


def test_transport_b2b_soumise_sans_prix(client, db):
    c = _client(db)
    resp = client.post("/api/v1/b2b-portal/demandes-transport", json={
        "client_id": c.id,
        "nb_camions": 3,
        "type_camion": "26T",
        "origine": "Port de Douala",
        "destination": "Yaounde",
    })
    assert resp.status_code == 201, resp.text
    data = resp.json()["data"]
    assert data["statut"] == "soumise"
    assert data["canal"] == "portail_b2b"
    assert data["prix_forfait"] is None  # jamais de tarif invente

    r = client.get("/api/v1/b2b-portal/demandes-transport",
                   params={"client_id": c.id})
    assert r.status_code == 200
    assert len(r.json()["data"]) == 1
    row = db.query(DemandeTransport).filter(DemandeTransport.id == data["id"]).first()
    assert row.prix_forfait is None
