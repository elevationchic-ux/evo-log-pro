"""Tests accreditation : habilitations expirees et par type."""
from datetime import date, timedelta
import pytest

from app.models.accreditation import Accreditation
from app.models.tenant import Company
from app.models.user import Role, User
from app.services.accreditation_service import AccreditationService


def _acc(db, code, type_acc, statut="actif", debut=None, fin=None, libelle="Acc"):
    a = Accreditation(company_id=1, user_id=1, code=code, libelle=libelle,
                      type=type_acc, date_debut=debut or date.today(),
                      date_fin=fin, statut=statut)
    db.add(a)
    db.commit()
    db.refresh(a)
    return a


def test_accreditations_expirees(db):
    """1 expiree (fin -5j), 1 valide (fin +90j), 1 revoquee."""
    _acc(db, "ACC-1", "permission", fin=date.today() - timedelta(days=5))
    _acc(db, "ACC-2", "permission", fin=date.today() + timedelta(days=90))
    _acc(db, "ACC-3", "deblocage", statut="revoque", fin=date.today() - timedelta(days=1))
    r = AccreditationService.accreditations(db)
    assert r["accreditations_total"] == 3
    assert r["expirees_a_renouveler"] == 1
    assert r["details_expirees"][0]["code"] == "ACC-1"
    assert r["par_type"]["permission"] == 2


def test_vide_honnete(db):
    r = AccreditationService.accreditations(db)
    assert r["accreditations"] == 0


# ── Agrément daté par module/sous-module ────────────────────────────────────
def _company(db, code="AGR"):
    c = Company(code=code, nom=f"{code} SA", is_active=True)
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


def _user(db, company, tag, level=3):
    role = Role(name=f"ROLE_{tag}_{company.id}", level=level)
    db.add(role)
    db.flush()
    u = User(username=f"agr_{tag}_{company.id}",
             email=f"agr_{tag}_{company.id}@t.cm",
             hashed_password="x", company_id=company.id,
             is_active=True, role_level=level)
    db.add(u)
    db.flush()
    u.roles.append(role)
    db.flush()
    return u


def test_prefixe_vers_code():
    from app.routers.v1.accreditations import _prefix_vers_code
    assert _prefix_vers_code("acconage") == "acconage.*"
    assert _prefix_vers_code("acconage.navire") == "acconage.navire.*"
    assert _prefix_vers_code("acconage.navire.read") == "acconage.navire.read"
    assert _prefix_vers_code("acconage.*") == "acconage.*"


def test_agrement_cree_unes_accreditation_par_module(client, db):
    """POST /agrement : chaque préfixe catalogue devient une accréditation
    datée à code joker, octroyée par l'admin (traçabilité)."""
    from app.main import app
    from app.core.security import get_current_user

    comp = _company(db)
    admin = _user(db, comp, "admin", level=1)
    cible = _user(db, comp, "stagiaire", level=3)
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        resp = client.post("/api/v1/accreditations/agrement", json={
            "user_id": cible.id,
            "libelle": "Stage logistique janvier",
            "prefixes": ["acconage", "acconage.navire"],
            "date_fin": str(date.today() + timedelta(days=30)),
            "motif": "Stage 1 mois",
        })
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["nb"] == 2
        codes = {a["permission_code"] for a in body["accreditations"]}
        assert codes == {"acconage.*", "acconage.navire.*"}
        assert all(a["octroye_par"] == admin.id for a in body["accreditations"])
        assert all(a["type"] == "permission" for a in body["accreditations"])
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_agrement_prefixe_inconnu_refuse(client, db):
    from app.main import app
    from app.core.security import get_current_user

    comp = _company(db, code="AGR2")
    admin = _user(db, comp, "admin2", level=1)
    cible = _user(db, comp, "cible2", level=3)
    app.dependency_overrides[get_current_user] = lambda: admin
    try:
        resp = client.post("/api/v1/accreditations/agrement", json={
            "user_id": cible.id, "libelle": "Test",
            "prefixes": ["module.inexistant"],
            "date_fin": str(date.today() + timedelta(days=10)),
        })
        assert resp.status_code == 400
    finally:
        app.dependency_overrides.pop(get_current_user, None)


def test_agrement_expiration_bloque_acces_moteur(db):
    """Le code joker accordé par agrément fonctionne pendant la période et
    disparaît automatiquement après date_fin (données conservées)."""
    from app.core import permissions as perms

    comp = _company(db, code="AGR3")
    user = _user(db, comp, "expire", level=3)
    # un code granulaire sur le role -> can() evalue les codes, pas le fallback
    from app.models.user import Permission
    perm = Permission(code="rh.employes.read", name="rh.employes.read",
                      domaine="rh", module="rh", sub_module="employes",
                      action="read", resource="employes")
    db.add(perm)
    db.flush()
    user.roles[0].permissions.append(perm)
    # agrément module acconage, en cours
    db.add(Accreditation(
        user_id=user.id, company_id=comp.id, libelle="Agrément acconage",
        type="permission", permission_code="acconage.*",
        statut="actif", date_debut=date.today() - timedelta(days=1),
        date_fin=date.today() + timedelta(days=5)))
    # agrément déjà expiré sur un autre module
    db.add(Accreditation(
        user_id=user.id, company_id=comp.id, libelle="Agrément transport",
        type="permission", permission_code="transport.*",
        statut="actif", date_debut=date.today() - timedelta(days=60),
        date_fin=date.today() - timedelta(days=1)))
    db.commit()

    assert perms.can(user, "acconage.navire.read") is True
    assert perms.can(user, "acconage.conteneur.create") is True
    assert perms.can(user, "transport.mission.read") is False  # expiré
    assert perms.can(user, "rh.employes.read") is True          # rôle conservé
