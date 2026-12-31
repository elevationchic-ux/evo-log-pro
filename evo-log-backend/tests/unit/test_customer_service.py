"""Tests du workflow customer service : demandes de retrait client.

Couvre le cycle metier : creation bloquee -> refus de validation si le
client a des factures impayees -> validation -> execution (bon de
livraison multi-signataires) -> signature.
"""
import time
from datetime import date

import pytest

from app.models.tiers import Client
from app.models.magasin import Article, Entrepot
from app.models.finance_ohada import FactureNew
from app.models.user import User
from app.services.customer_service_service import (
    CustomerServiceService, CustomerServiceError,
    DemandeTransportService, DemandeTransportError,
    NantissementService, NantissementError,
    ReclamationService, ReclamationError,
)


def _ts():
    return int(time.time() * 1_000_000) % 100_000_000


def _acteur(db, tag="u"):
    u = User(username=f"cs-{tag}-{_ts()}", email=f"cs-{tag}-{_ts()}@test.cm",
             hashed_password="x", full_name=f"Agent {tag}", is_active=True)
    db.add(u)
    db.commit()
    return u


def _client(db, tag="cli"):
    c = Client(code=f"CLI-CS-{_ts()}-{tag}", name=f"Client CS {tag}")
    db.add(c)
    db.commit()
    return c


def _article(db):
    a = Article(code=f"ART-CS-{_ts()}", designation="Riz 25 kg", poids_kg=25)
    db.add(a)
    db.commit()
    return a


def _facture_impayee(db, client):
    from datetime import date
    f = FactureNew(
        numero_facture=f"FAC-CS-{_ts()}", client_id=client.id,
        type_facture="vente", date_emission=date.today(),
        montant_ht=100000, montant_tva=19250, montant_ttc=119250,
        statut="emise", solde_restant=119250)
    db.add(f)
    db.commit()
    return f


def test_creation_toujours_bloquee(db):
    c, a = _client(db), _article(db)
    u = _acteur(db)
    d = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=50, user=u,
        vehicules=[{"matricule": "LT-001-A"}, {"matricule": "LT-002-A"}])
    assert d.statut == "bloquee"
    assert d.reference.startswith("RET-")
    data = CustomerServiceService.detail(db, d.id)
    assert data["matricules"] == ["LT-001-A", "LT-002-A"]
    assert data["executable"] is False


def test_validation_refusee_si_client_non_en_regle(db):
    c, a = _client(db, "debt"), _article(db)
    u = _acteur(db)
    _facture_impayee(db, c)
    d = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=10, user=u)
    with pytest.raises(CustomerServiceError, match="non en regle"):
        CustomerServiceService.valider(db, d.id, user=u)
    # La demande reste bloquee.
    assert CustomerServiceService.detail(db, d.id)["statut"] == "bloquee"


def test_cycle_complet_valider_executor_signer(db):
    c, a = _client(db, "ok"), _article(db)
    u = _acteur(db)
    d = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=100, unite="sacs",
        conditionnement="sac 25 kg", user=u,
        vehicules=[{"matricule": "LT-777-B", "quantite": 20}])

    regle = CustomerServiceService.verifier_client_en_regle(db, c.id)
    assert regle["en_regle"] is True

    v = CustomerServiceService.valider(db, d.id, user=u, motif="solde verifie")
    assert v["statut"] == "validee"
    assert v["executable"] is True

    # Impossible d'executer deux fois.
    e = CustomerServiceService.executer(db, d.id, user=u)
    assert e["statut"] == "executee"
    assert e["reference_bon"].startswith("BL-")
    assert e["bon_livraison"]["matricules"] == ["LT-777-B"]
    assert e["bon_livraison"]["signatures"]["representant_client"]["nom"] is None
    with pytest.raises(CustomerServiceError, match="pas executable"):
        CustomerServiceService.executer(db, d.id, user=u)

    s = CustomerServiceService.signer(
        db, d.id, role="representant_client",
        nom_signataire="M. Diallo", user=u)
    assert s["signatures"]["representant_client"]["nom"] == "M. Diallo"
    # Double signature refusee.
    with pytest.raises(CustomerServiceError, match="deja signe"):
        CustomerServiceService.signer(
            db, d.id, role="representant_client",
            nom_signataire="Autre", user=u)
    # Role inconnu refuse.
    with pytest.raises(CustomerServiceError, match="Role de signature"):
        CustomerServiceService.signer(
            db, d.id, role="inconnu", nom_signataire="X", user=u)


def test_rejet_motif_obligatoire(db):
    c, a = _client(db), _article(db)
    u = _acteur(db)
    d = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=5, user=u)
    with pytest.raises(CustomerServiceError, match="motif"):
        CustomerServiceService.rejeter(db, d.id, user=u, motif="")
    r = CustomerServiceService.rejeter(db, d.id, user=u, motif="stock insuffisant")
    assert r["statut"] == "rejetee"
    assert r["motif_rejet"] == "stock insuffisant"


def _compagnie(db, tag="co"):
    from app.models.tenant import Company
    co = Company(code=f"CO-CS-{_ts()}-{tag}", nom=f"Societe {tag}")
    db.add(co)
    db.commit()
    return co


def _user_avec_role(db, company_id, role_name, tag="r"):
    from app.models.user import Role, user_roles
    role = db.query(Role).filter(Role.name == role_name).first()
    if role is None:
        role = Role(name=role_name, level=2, is_system=True)
        db.add(role)
        db.commit()
    u = User(username=f"csr-{tag}-{_ts()}", email=f"csr-{tag}-{_ts()}@test.cm",
             hashed_password="x", full_name=f"Role {tag}", is_active=True,
             company_id=company_id)
    db.add(u)
    db.commit()
    db.execute(user_roles.insert().values(user_id=u.id, role_id=role.id))
    db.commit()
    return u


def _notifications(db, demande_id):
    from app.models.notifications import Notification
    return db.query(Notification).filter(
        Notification.categorie == "customer_service").all()


def test_creation_notifie_les_departements(db):
    """Transcript : une demande (surtout B2B) notifie magasin, transport
    et comptabilite ; le CS est notifie pour les demandes B2B."""
    co = _compagnie(db)
    c = _client(db, "notif")
    c.company_id = co.id
    db.commit()
    a = _article(db)
    _user_avec_role(db, co.id, "CHEF_MAGASIN", "mag")
    _user_avec_role(db, co.id, "COMPTABLE", "compta")
    _user_avec_role(db, co.id, "CHEF_PARC", "transport")
    _user_avec_role(db, co.id, "RESPONSABLE_COMMERCIAL", "cs")
    u = _acteur(db)

    # Demande B2B avec vehicules : les 4 departements sont notifies.
    d = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=30, user=u,
        canal="b2b_portal",
        vehicules=[{"matricule": "LT-900-A"}, {"matricule": "LT-901-A"}])
    notifs = _notifications(db, d.id)
    deptes = {n.donnees["departement"] for n in notifs}
    assert deptes == {"magasin", "transport", "comptabilite", "customer_service"}
    # Chaque notif pointe la demande et reste honnete (statut envoye).
    assert all(n.donnees["demande_id"] == d.id for n in notifs)
    assert all(n.statut == "envoye" for n in notifs)


def test_creation_sans_vehicules_ne_notifie_pas_le_transport(db):
    co = _compagnie(db, "nv")
    c = _client(db, "nv")
    c.company_id = co.id
    db.commit()
    a = _article(db)
    _user_avec_role(db, co.id, "CHEF_MAGASIN", "mag2")
    _user_avec_role(db, co.id, "COMPTABLE", "compta2")
    _user_avec_role(db, co.id, "CHEF_PARC", "trans2")
    _user_avec_role(db, co.id, "RESPONSABLE_COMMERCIAL", "cs2")
    u = _acteur(db)

    # Saisie directe par le CS, sans vehicule : magasin + compta seulement,
    # pas de transport (rien a preparer) ni de CS (c'est lui qui saisit).
    d = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=10, user=u)
    deptes = {n.donnees["departement"] for n in _notifications(db, d.id)}
    assert deptes == {"magasin", "comptabilite"}


def test_filtres_liste_par_code_article_et_dates(db):
    c, a = _client(db), _article(db)
    u = _acteur(db)
    d = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=7, user=u)
    rows = CustomerServiceService.lister(db, code_article=a.code)
    assert any(r["id"] == d.id for r in rows)
    rows = CustomerServiceService.lister(db, code_article="INEXISTANT-XXX")
    assert all(r["id"] != d.id for r in rows)
    rows = CustomerServiceService.lister(db, statut="executee")
    assert all(r["id"] != d.id for r in rows)


# ---------------------------------------------------------------------
# Demandes de transport (besoin client : camions + forfait par le CS)
# ---------------------------------------------------------------------

def test_transport_creation_soumise_sans_prix(db):
    c = _client(db, "tr")
    u = _acteur(db)
    d = DemandeTransportService.creer_demande(
        db, client_id=c.id, nb_camions=5, type_camion="camion",
        origine="Port de Douala", destination="Yaounde",
        date_debut=date(2026, 1, 10), date_fin=date(2026, 1, 20),
        user=u)
    assert d.statut == "soumise"
    assert d.reference.startswith("TR-")
    # Jamais de prix a la creation : le CS n'a pas encore cause.
    data = DemandeTransportService.detail(db, d.id)
    assert data["prix_forfait"] is None
    assert data["tarifable"] is True
    assert data["nb_camions"] == 5


def test_transport_cycle_tarifer_confirmer(db):
    c = _client(db, "tr2")
    u = _acteur(db)
    d = DemandeTransportService.creer_demande(
        db, client_id=c.id, nb_camions=3, destination="Kribi", user=u)

    # Impossible de confirmer avant tarification.
    with pytest.raises(DemandeTransportError, match="tarifee"):
        DemandeTransportService.confirmer(db, d.id, user=u)

    t = DemandeTransportService.tarifer(
        db, d.id, user=u, prix_forfait=150000, mode_tarif="forfait",
        motif="forfait negocie avec le client")
    assert t["statut"] == "tarifee"
    assert t["prix_forfait"] == 150000.0
    assert t["confirmable"] is True

    # Une demande tariffée ne peut plus etre tariffée.
    with pytest.raises(DemandeTransportError, match="soumise"):
        DemandeTransportService.tarifer(db, d.id, user=u, prix_forfait=1)

    cf = DemandeTransportService.confirmer(db, d.id, user=u)
    assert cf["statut"] == "confirmee"


def test_transport_lier_mission_creee_et_unique(db):
    """Une demande confirmee se planifie en mission reelle ; une seule
    mission par demande, et uniquement apres confirmation."""
    from app.models.transport import Mission

    c = _client(db, "trm")
    u = _acteur(db)
    d = DemandeTransportService.creer_demande(
        db, client_id=c.id, nb_camions=4, type_camion="26T",
        origine="Port de Douala", destination="Yaounde",
        date_debut=date(2026, 2, 1), user=u)

    # Refuse avant confirmation.
    with pytest.raises(DemandeTransportError, match="confirmee"):
        DemandeTransportService.lier_mission(db, d.id, user=u)

    DemandeTransportService.tarifer(db, d.id, user=u, prix_forfait=200000)
    DemandeTransportService.confirmer(db, d.id, user=u)

    out = DemandeTransportService.lier_mission(db, d.id, user=u)
    assert out["statut"] == "confirmee"
    assert out["planifiable"] is False
    assert out["mission_id"] is not None

    m = db.query(Mission).filter(Mission.id == out["mission_id"]).first()
    assert m is not None
    assert m.client_id == c.id
    assert m.type_mission == "transport_client"
    assert m.point_depart == "Port de Douala"
    assert m.point_arrivee == "Yaounde"
    assert m.statut.value == "planifiee" if hasattr(m.statut, "value") else m.statut == "planifiee"

    # Une seule mission par demande.
    with pytest.raises(DemandeTransportError, match="deja liee"):
        DemandeTransportService.lier_mission(db, d.id, user=u)

    # La meme mission ne peut pas servir deux demandes.
    d2 = DemandeTransportService.creer_demande(
        db, client_id=c.id, nb_camions=1, user=u)
    DemandeTransportService.tarifer(db, d2.id, user=u, prix_forfait=50000)
    DemandeTransportService.confirmer(db, d2.id, user=u)
    with pytest.raises(DemandeTransportError, match="deja liee"):
        DemandeTransportService.lier_mission(
            db, d2.id, user=u, mission_id=m.id)


def test_transport_refus_et_annulation_motif(db):
    c = _client(db, "tr3")
    u = _acteur(db)
    d = DemandeTransportService.creer_demande(
        db, client_id=c.id, nb_camions=2, user=u)
    with pytest.raises(DemandeTransportError, match="motif"):
        DemandeTransportService.refuser(db, d.id, user=u, motif="")
    r = DemandeTransportService.refuser(db, d.id, user=u, motif="capacité insuffisante")
    assert r["statut"] == "refusee"
    assert r["motif_refus"] == "capacité insuffisante"

    d2 = DemandeTransportService.creer_demande(
        db, client_id=c.id, nb_camions=1, user=u)
    a = DemandeTransportService.annuler(db, d2.id, user=u, motif="client reporte")
    assert a["statut"] == "annulee"

    d3 = DemandeTransportService.creer_demande(
        db, client_id=c.id, nb_camions=1, user=u)
    DemandeTransportService.tarifer(db, d3.id, user=u, prix_forfait=50000)
    DemandeTransportService.confirmer(db, d3.id, user=u)
    with pytest.raises(DemandeTransportError, match="soumise ou tariffée"):
        DemandeTransportService.refuser(
            db, d3.id, user=u, motif="arrêt demandé après confirmation")


def test_transport_rejette_dates_inversees_valeurs_non_finies_et_tarif_non_fini(db):
    c = _client(db, "tr-validation")
    u = _acteur(db)

    with pytest.raises(DemandeTransportError, match="date de fin"):
        DemandeTransportService.creer_demande(
            db, client_id=c.id, nb_camions=1, user=u,
            date_debut=date(2026, 2, 2), date_fin=date(2026, 2, 1))

    with pytest.raises(DemandeTransportError, match="tonnage"):
        DemandeTransportService.creer_demande(
            db, client_id=c.id, tonnage=float("nan"), user=u)

    d = DemandeTransportService.creer_demande(
        db, client_id=c.id, nb_camions=1, user=u)
    with pytest.raises(DemandeTransportError, match="prix forfait"):
        DemandeTransportService.tarifer(
            db, d.id, user=u, prix_forfait=float("inf"))


def test_transport_besoin_vide_refuse(db):
    c = _client(db, "tr4")
    u = _acteur(db)
    with pytest.raises(DemandeTransportError, match="besoin"):
        DemandeTransportService.creer_demande(db, client_id=c.id, user=u)


# ---------------------------------------------------------------------
# Nantissements (tierce detention / financement BGF)
# ---------------------------------------------------------------------

def _silo(db, tag="silo"):
    from app.models.magasin import Entrepot
    e = Entrepot(code=f"SIL-{_ts()}-{tag}", nom=f"Silo {tag}")
    db.add(e)
    db.commit()
    return e


def _stock(db, article, entrepot, dispo):
    from app.models.magasin import Stock
    s = Stock(code_article=article.code, designation=article.designation,
              quantite_disponible=dispo, entrepot_id=entrepot.id, is_active=True)
    db.add(s)
    db.commit()
    return s


def test_nantissement_cycle_et_levement(db):
    c = _client(db, "nan")
    a = _article(db)
    silo = _silo(db)
    u = _acteur(db)
    n = NantissementService.creer(
        db, client_id=c.id, code_article=a.code, quantite_nantie=40,
        article_id=a.id, entrepot_id=silo.id, financier="BGF",
        reference_financement="CR-BGF-001", montant_financement=5000000,
        motif="financement matieres premieres", user=u)
    assert n.statut == "actif"
    assert n.reference.startswith("NAN-")
    qte = NantissementService.quantite_nantie_active(
        db, code_article=a.code, entrepot_id=silo.id)
    assert qte == 40.0

    # Double levee refusee.
    NantissementService.lever(db, n.id, user=u, motif="credit solde")
    assert NantissementService.detail(db, n.id)["statut"] == "leve"
    assert NantissementService.quantite_nantie_active(
        db, code_article=a.code, entrepot_id=silo.id) == 0.0
    with pytest.raises(NantissementError, match="deja leve"):
        NantissementService.lever(db, n.id, user=u)


def test_nantissement_alerte_externe_queuee(db):
    """Un nantissement alerte les gestionnaires par le canal externe
    (webhook SMS/WhatsApp) - au tampon, jamais d'envoi simule."""
    from app.models.user import Role, user_roles
    from app.services import escalation_service

    co = _compagnie(db, "nanx")
    c = _client(db, "nanx")
    c.company_id = co.id
    db.commit()
    a = _article(db)

    role = db.query(Role).filter(Role.name == "CHEF_MAGASIN").first()
    if role is None:
        role = Role(name="CHEF_MAGASIN", level=2, is_system=True)
        db.add(role)
        db.commit()
    u = User(username=f"nanx-{_ts()}", email=f"nanx-{_ts()}@test.cm",
             hashed_password="x", full_name="Chef", is_active=True,
             company_id=co.id, phone="+237600000001")
    db.add(u)
    db.commit()
    db.execute(user_roles.insert().values(user_id=u.id, role_id=role.id))
    db.commit()

    avant = len(escalation_service._pending_alerts)
    NantissementService.creer(
        db, client_id=c.id, code_article=a.code, quantite_nantie=10,
        article_id=a.id, financier="BGF", user=_acteur(db))
    assert len(escalation_service._pending_alerts) == avant + 1
    alerte = escalation_service._pending_alerts[-1]
    assert alerte["domaine"] == "nantissement"
    assert alerte["entite_type"] == "nantissement"
    assert alerte["recipients"] == [{"user_id": u.id, "phone": "+237600000001"}]
    escalation_service._pending_alerts.pop()


def test_execution_refusee_sur_marchandise_nantie(db):
    """Le silo est bloque : la part nantie ne sort pas au client."""
    c = _client(db, "nan2")
    a = _article(db)
    silo = _silo(db, "n2")
    u = _acteur(db)
    _stock(db, a, silo, dispo=100)
    NantissementService.creer(
        db, client_id=c.id, code_article=a.code, quantite_nantie=60,
        article_id=a.id, entrepot_id=silo.id, financier="BGF", user=u)

    # Valider puis tenter d'executer 50 sacs : prelevable = 100-60 = 40.
    d = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=50, user=u,
        entrepot_id=silo.id)
    CustomerServiceService.valider(db, d.id, user=u)
    with pytest.raises(CustomerServiceError, match="nanti"):
        CustomerServiceService.executer(db, d.id, user=u)

    # 40 sacs = pile le prelevable : executable.
    d2 = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=40, user=u,
        entrepot_id=silo.id)
    CustomerServiceService.valider(db, d2.id, user=u)
    e = CustomerServiceService.executer(db, d2.id, user=u)
    assert e["statut"] == "executee"

    # Apres levee, les 50 sacs passent.
    n = NantissementService.lister(db, code_article=a.code, statut="actif")[0]
    NantissementService.lever(db, n["id"], user=u, motif="credit rembourse")
    d3 = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=50, user=u,
        entrepot_id=silo.id)
    CustomerServiceService.valider(db, d3.id, user=u)
    assert CustomerServiceService.executer(db, d3.id, user=u)["statut"] == "executee"


def test_nantissement_global_et_demande_sans_silo_bloquent_execution(db):
    c = _client(db, "global")
    a = _article(db)
    silo = _silo(db, "global")
    u = _acteur(db)
    _stock(db, a, silo, dispo=100)

    n = NantissementService.creer(
        db, client_id=c.id, code_article=a.code, quantite_nantie=60,
        article_id=a.id, financier="BGF", user=u)
    d = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=50, user=u,
        entrepot_id=silo.id)
    CustomerServiceService.valider(db, d.id, user=u)
    with pytest.raises(CustomerServiceError, match="nanti"):
        CustomerServiceService.executer(db, d.id, user=u)

    NantissementService.lever(db, n.id, user=u, motif="allocation corrigee")
    n_silo = NantissementService.creer(
        db, client_id=c.id, code_article=a.code, quantite_nantie=60,
        article_id=a.id, entrepot_id=silo.id, financier="BGF", user=u)
    d_sans_silo = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=50, user=u)
    CustomerServiceService.valider(db, d_sans_silo.id, user=u)
    with pytest.raises(CustomerServiceError, match="nanti"):
        CustomerServiceService.executer(db, d_sans_silo.id, user=u)
    assert NantissementService.detail(db, n_silo.id)["statut"] == "actif"


def test_json_dossier_invalide_revient_au_valeur_par_defaut():
    from app.services.customer_service_service import _json_loads

    assert _json_loads("{", []) == []


# ---------------------------------------------------------------------
# Journal d'audit + assignation + reclamations + pilotage (CS complet)
# ---------------------------------------------------------------------

def test_journal_trace_les_transitions(db):
    """Chaque transition laisse une ligne CSAction immuable."""
    from app.services.customer_service_service import (
        tableau_de_bord, rapport_activite, dossier_client)
    c, a = _client(db, "jr"), _article(db)
    u = _acteur(db)
    d = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=12, user=u)
    CustomerServiceService.valider(db, d.id, user=u, motif="ok")
    CustomerServiceService.executer(db, d.id, user=u)

    hist = CustomerServiceService.historique(db, "demande_retrait", d.id)
    actions = [h["action"] for h in hist]
    assert actions == ["cree", "validee", "executee"]
    assert all(h["user_id"] == u.id for h in hist)
    assert hist[1]["details"]["motif"] == "ok"


def test_journal_ne_masque_pas_une_erreur_de_delegation(db, monkeypatch):
    from app.core import permissions
    from app.routers.v1 import customer_service as router
    from app.services import delegation_service

    user = _acteur(db, "delegation-error")
    monkeypatch.setattr(permissions, "can", lambda *_: False)

    def delegation_en_erreur(*_args, **_kwargs):
        raise RuntimeError("delegation backend unavailable")

    monkeypatch.setattr(delegation_service, "delegated_can", delegation_en_erreur)
    with pytest.raises(RuntimeError, match="delegation backend unavailable"):
        router._check_lecture_dossier(db, user, "demande_retrait")


def test_assignation_demande(db):
    c, a = _client(db, "asg"), _article(db)
    u, agent = _acteur(db, "chef"), _acteur(db, "agent")
    d = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=3, user=u)
    out = CustomerServiceService.assigner(db, d.id, assigne_a=agent.id, user=u)
    assert out["assigne_a"] == agent.id
    assert out["assigne_nom"] == agent.full_name
    hist = CustomerServiceService.historique(db, "demande_retrait", d.id)
    assert hist[-1]["action"] == "assignee"
    assert hist[-1]["details"]["vers"] == agent.id
    # Desassignation.
    out2 = CustomerServiceService.assigner(db, d.id, assigne_a=None, user=u)
    assert out2["assigne_a"] is None
    with pytest.raises(CustomerServiceError, match="introuvable"):
        CustomerServiceService.assigner(db, d.id, assigne_a=999999, user=u)


def test_reclamation_cycle_complet(db):
    from app.services.customer_service_service import ReclamationService, ReclamationError
    c = _client(db, "rec")
    u = _acteur(db)
    r = ReclamationService.creer(
        db, client_id=c.id, type_reclamation="avarie", gravite="haute",
        description="Sacs dechires a la livraison", montant_reclame=250000, user=u)
    assert r.statut == "declaree"
    assert r.reference.startswith("REC-")

    # Type invalide refuse.
    with pytest.raises(ReclamationError, match="Type"):
        ReclamationService.creer(db, client_id=c.id,
                                  type_reclamation="inconnu",
                                  description="x", user=u)

    ReclamationService.instruire(db, r.id, user=u)
    assert ReclamationService.detail(db, r.id)["statut"] == "en_instruction"

    # Resolution sans motif refusee.
    with pytest.raises(ReclamationError, match="resolution"):
        ReclamationService.resoudre(db, r.id, user=u, resolution="")
    res = ReclamationService.resoudre(
        db, r.id, user=u, resolution="Avarie confirmee, remise de 10%",
        montant_indemnite=25000)
    assert res["statut"] == "resolue"
    assert res["montant_indemnite"] == 25000.0

    # Refus apres resolution impossible.
    with pytest.raises(ReclamationError, match="cloturee"):
        ReclamationService.refuser(db, r.id, user=u, motif="non")

    clo = ReclamationService.cloturer(db, r.id, user=u)
    assert clo["statut"] == "cloturee"

    # Journal complet du litige.
    hist = CustomerServiceService.historique(db, "reclamation", r.id)
    assert [h["action"] for h in hist] == [
        "declaree", "en_instruction", "resolue", "cloturee"]


def test_reclamation_refus_motif_obligatoire(db):
    from app.services.customer_service_service import ReclamationService, ReclamationError
    c = _client(db, "rec2")
    u = _acteur(db)
    r = ReclamationService.creer(
        db, client_id=c.id, type_reclamation="retard",
        description="Livraison 3 jours de retard", user=u)
    with pytest.raises(ReclamationError, match="motif"):
        ReclamationService.refuser(db, r.id, user=u, motif=" ")
    out = ReclamationService.refuser(db, r.id, user=u, motif="delai contractuel respecte")
    assert out["statut"] == "refusee"
    assert out["motif_refus"] == "delai contractuel respecte"


def test_reclamation_refuse_montants_non_finis(db):
    c = _client(db, "recl-montant")
    u = _acteur(db)
    with pytest.raises(ReclamationError, match="montant reclame"):
        ReclamationService.creer(
            db, client_id=c.id, type_reclamation="avarie",
            description="Avarie constatee", montant_reclame=float("nan"),
            user=u)

    r = ReclamationService.creer(
        db, client_id=c.id, type_reclamation="avarie",
        description="Avarie constatee", user=u)
    with pytest.raises(ReclamationError, match="indemnite"):
        ReclamationService.resoudre(
            db, r.id, user=u, resolution="Decision motivee",
            montant_indemnite=float("inf"))


def test_reclamation_operation_liee_appartient_au_meme_client(db):
    from app.services.customer_service_service import ReclamationService, ReclamationError

    client, autre_client = _client(db, "recl-owner"), _client(db, "recl-other")
    article = _article(db)
    user = _acteur(db, "recl-owner")
    retrait = CustomerServiceService.creer_demande(
        db, client_id=client.id, article_id=article.id, quantite=1, user=user)
    transport = DemandeTransportService.creer_demande(
        db, client_id=client.id, nb_camions=1, destination="Douala", user=user)

    reclamation = ReclamationService.creer(
        db, client_id=client.id, type_reclamation="retard",
        description="Retard de livraison", demande_retrait_id=retrait.id,
        demande_transport_id=transport.id, user=user)
    assert reclamation.demande_retrait_id == retrait.id
    assert reclamation.demande_transport_id == transport.id

    with pytest.raises(ReclamationError, match="doit appartenir au client"):
        ReclamationService.creer(
            db, client_id=autre_client.id, type_reclamation="retard",
            description="Réclamation liée au mauvais retrait",
            demande_retrait_id=retrait.id, user=user)
    with pytest.raises(ReclamationError, match="doit appartenir au client"):
        ReclamationService.creer(
            db, client_id=autre_client.id, type_reclamation="retard",
            description="Réclamation liée au mauvais transport",
            demande_transport_id=transport.id, user=user)


def test_tableau_de_bord_et_dossier_client(db):
    from app.services.customer_service_service import (
        tableau_de_bord, dossier_client)
    c = _client(db, "dash")
    a = _article(db)
    u = _acteur(db)
    d = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=8, user=u)
    CustomerServiceService.valider(db, d.id, user=u)

    tdb = tableau_de_bord(db)
    assert tdb["demandes_retrait"].get("validee", 0) >= 1
    assert tdb["demandes_retrait"].get("bloquee", 0) >= 0
    assert "dossier_le_plus_ancien_jours" in tdb

    dossier = dossier_client(db, c.id)
    assert dossier["client_id"] == c.id
    assert dossier["compteurs"]["retraits"] >= 1
    assert dossier["solvabilite"]["en_regle"] is True
    assert any(x["id"] == d.id for x in dossier["demandes_retrait"])


def test_rapport_activite_scope_visibilite(db):
    """Le rapport groupe la production par agent ; un agent standard ne
    voit que ses propres actions (perimetre visible_user_ids)."""
    from app.services.customer_service_service import rapport_activite
    c, a = _client(db, "rap"), _article(db)
    u1, u2 = _acteur(db, "a1"), _acteur(db, "a2")
    d1 = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=1, user=u1)
    CustomerServiceService.valider(db, d1.id, user=u1)
    d2 = CustomerServiceService.creer_demande(
        db, client_id=c.id, article_id=a.id, quantite=2, user=u2)

    # u1 sans company_id -> visible_user_ids = {lui} ; u2 est filtre.
    r1 = rapport_activite(db, u1)
    agents1 = {ag["user_id"] for ag in r1["agents"]}
    assert u1.id in agents1
    assert u2.id not in agents1
    total_u1 = sum(ag["total"] for ag in r1["agents"] if ag["user_id"] == u1.id)
    assert total_u1 == 2  # cree + validee

    r2 = rapport_activite(db, u2)
    assert any(ag["user_id"] == u2.id and ag["total"] == 1 for ag in r2["agents"])
