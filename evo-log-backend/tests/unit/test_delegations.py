"""Tests des delegations / suppleance (app/services/delegation_service)."""
from datetime import date, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.delegation import Delegation
from app.models.tenant import Company
from app.models.user import Role, User
from app.services import delegation_service


def _company(db: Session) -> Company:
    c = Company(nom="DelTest SA", code=f"DEL-{date.today().toordinal()}")
    db.add(c)
    db.flush()
    return c


def _user(db: Session, company_id: int, tag: str, level: int = 3) -> User:
    role = Role(name=f"ROLE_{tag}_{company_id}", level=level)
    db.add(role)
    db.flush()
    u = User(username=f"del_{tag}_{company_id}", email=f"del_{tag}_{company_id}@t.cm",
             hashed_password="x", company_id=company_id, is_active=True)
    db.add(u)
    db.flush()
    u.roles.append(role)
    db.flush()
    return u


def _delegation(db: Session, company_id: int, titulaire: User, suppleant: User,
                debut=None, fin=None, actif=True) -> Delegation:
    today = date.today()
    d = Delegation(
        company_id=company_id, titulaire_id=titulaire.id, suppleant_id=suppleant.id,
        date_debut=debut or today - timedelta(days=1),
        date_fin=fin or today + timedelta(days=7),
        actif=actif,
    )
    db.add(d)
    db.flush()
    return d


class TestDelegationService:
    def test_active_delegations_fenetre(self, db: Session):
        comp = _company(db)
        t = _user(db, comp.id, "tit")
        s = _user(db, comp.id, "sup")
        _delegation(db, comp.id, t, s)
        _delegation(db, comp.id, t, s, debut=date.today() + timedelta(days=30),
                    fin=date.today() + timedelta(days=40))  # future
        _delegation(db, comp.id, t, s, debut=date.today() - timedelta(days=40),
                    fin=date.today() - timedelta(days=30), actif=False)  # inactive

        actives = delegation_service.active_delegations(
            db, company_id=comp.id, user_id=s.id, as_suppleant=True)
        assert len(actives) == 1

    def test_delegated_can_herite_des_droits(self, db: Session):
        from app.models.user import Permission
        comp = _company(db)
        # titulaire avec un role level 1 (ADMIN-like) -> effective 1 -> bypass can()
        t = _user(db, comp.id, "admin", level=1)
        s = _user(db, comp.id, "op", level=3)
        # une permission granulaire sur le role de l'operateur -> can() sort
        # du repli legacy et evalue strictement les codes
        perm = Permission(code="rh.employes.read", name="rh.employes.read",
                          domaine="rh", module="rh", sub_module="employes",
                          action="read", resource="employes")
        db.add(perm)
        db.flush()
        s.roles[0].permissions.append(perm)
        db.flush()
        _delegation(db, comp.id, t, s)

        from app.core.permissions import can
        # l'operateur n'a pas le droit, mais son titulaire (level 1) bypass
        assert not can(s, "finance.journal.read")
        assert delegation_service.delegated_can(db, s, "finance.journal.read")

    def test_delegated_can_sans_delegation(self, db: Session):
        comp = _company(db)
        s = _user(db, comp.id, "solo", level=3)
        assert not delegation_service.delegated_can(db, s, "x.y.read")

    def test_delegated_can_hors_periode(self, db: Session):
        comp = _company(db)
        t = _user(db, comp.id, "chef", level=2)
        s = _user(db, comp.id, "remp", level=3)
        _delegation(db, comp.id, t, s,
                    debut=date.today() - timedelta(days=40),
                    fin=date.today() - timedelta(days=30))
        assert not delegation_service.delegated_can(db, s, "x.y.read")

    def test_delegated_can_isole_par_tenant(self, db: Session):
        comp_a = _company(db)
        comp_b = Company(nom="Autre SA", code=f"AUT-{date.today().toordinal()}")
        db.add(comp_b)
        db.flush()
        t = _user(db, comp_a.id, "ta", level=1)
        s = _user(db, comp_b.id, "sb", level=3)  # autre tenant
        _delegation(db, comp_a.id, t, s)  # delegation dans comp_a mais suppleant de comp_b

        # la delegation est scopee company_id=comp_a ; le suppleant de comp_b
        # a company_id=comp_b -> active_delegations filtre par son company_id
        assert not delegation_service.delegated_can(db, s, "x.y.read")

    def test_check_overlap(self, db: Session):
        comp = _company(db)
        t = _user(db, comp.id, "ovl")
        _delegation(db, comp.id, t, _user(db, comp.id, "s1"))
        assert delegation_service.check_overlap(
            db, t.id, date.today(), date.today() + timedelta(days=3))
        assert not delegation_service.check_overlap(
            db, t.id, date.today() + timedelta(days=60),
            date.today() + timedelta(days=70))
