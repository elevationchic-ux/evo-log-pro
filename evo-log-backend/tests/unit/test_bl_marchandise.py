"""Tests B/L par marchandise : plusieurs connaissements par navire,
navire rattache a un client."""
import time

from app.models.acconage import Navire, BLMarchandise
from app.models.tiers import Client
from app.models.magasin import Article


def _ts():
    return int(time.time() * 1_000_000) % 100_000_000


def test_navire_rattache_a_un_client(db):
    c = Client(code=f"CLI-BL-{_ts()}", name=f"Client BL {_ts()}")
    db.add(c)
    db.commit()
    n = Navire(nom=f"MV-BL-{_ts()}", client_id=c.id)
    db.add(n)
    db.commit()
    db.refresh(n)
    assert n.client_id == c.id
    assert n.client.name == c.name


def test_plusieurs_bl_par_navire_avec_marchandises(db):
    """Un navire porte plusieurs B/L, chacun avec son numero et sa
    marchandise (ex : riz 25 kg et riz 50 kg = articles distincts)."""
    uid = _ts()
    n = Navire(nom=f"MV-BL2-{uid}")
    a25 = Article(code=f"RIZ25-{uid}", designation="Riz 25 kg", poids_kg=25)
    a50 = Article(code=f"RIZ50-{uid}", designation="Riz 50 kg", poids_kg=50)
    db.add_all([n, a25, a50])
    db.commit()

    bl1 = BLMarchandise(
        numero_bl=f"BL-{uid}-A", navire_id=n.id, article_id=a25.id,
        quantite=400, unite="sacs", conditionnement="sac 25 kg",
        poids_total_kg=10000, statut="declare")
    bl2 = BLMarchandise(
        numero_bl=f"BL-{uid}-B", navire_id=n.id, article_id=a50.id,
        quantite=200, unite="sacs", conditionnement="sac 50 kg",
        poids_total_kg=10000, statut="declare")
    db.add_all([bl1, bl2])
    db.commit()

    rows = db.query(BLMarchandise).filter(BLMarchandise.navire_id == n.id).all()
    assert len(rows) == 2
    par_code = {r.article.code: r for r in rows}
    assert par_code[f"RIZ25-{uid}"].quantite == 400
    assert par_code[f"RIZ50-{uid}"].quantite == 200
