"""Tests du moteur d'escalades generique (app/services/escalation_service)."""
from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.models.customer_support import SupportTicket
from app.models.escalation import Escalation, EscalationPolicy
from app.models.notifications import Notification
from app.models.tenant import Company
from app.models.user import Role, User
from app.services import escalation_service


def _company(db: Session) -> Company:
    c = Company(nom="EscTest SA", code=f"ESC-{datetime.utcnow().microsecond}")
    db.add(c)
    db.flush()
    return c


def _user_with_role(db: Session, company_id: int, role_name: str = "CHEF_MAGASIN") -> User:
    role = db.query(Role).filter(Role.name == role_name).first()
    if role is None:
        role = Role(name=role_name, level=2)
        db.add(role)
        db.flush()
    u = User(username=f"esc_{role_name.lower()}_{company_id}",
             email=f"esc_{role_name.lower()}_{company_id}@test.cm",
             hashed_password="x", company_id=company_id, is_active=True)
    db.add(u)
    db.flush()
    u.roles.append(role)
    db.flush()
    return u


def _ticket(db: Session, company_id: int, hours_ago: float,
            priorite: str = "haute", statut: str = "ouvert") -> SupportTicket:
    t = SupportTicket(
        reference=f"TIC-ESC-{int(hours_ago)}-{company_id}",
        sujet="Incident test escalade",
        priorite=priorite, statut=statut, company_id=company_id,
        created_at=datetime.utcnow() - timedelta(hours=hours_ago),
    )
    db.add(t)
    db.flush()
    return t


def _policy(db: Session, company_id: int, paliers, domaine="support_ticket",
            severite_min="normale") -> EscalationPolicy:
    p = EscalationPolicy(company_id=company_id, domaine=domaine,
                         paliers=paliers, severite_min=severite_min, actif=True)
    db.add(p)
    db.flush()
    return p


class TestEscalationEngine:
    def test_scan_cree_escalade_et_notification(self, db: Session):
        comp = _company(db)
        _user_with_role(db, comp.id)
        _policy(db, comp.id, [{"role": "CHEF_MAGASIN", "delai_heures": 1}])
        t = _ticket(db, comp.id, hours_ago=5)

        res = escalation_service.scan_company(db, comp.id)
        db.flush()

        assert res["escalades_creees"] == 1
        esc = db.query(Escalation).filter_by(entite_id=t.id).one()
        assert esc.niveau == 1 and esc.role_cible == "CHEF_MAGASIN"
        assert esc.statut == "ouverte"
        notif = db.query(Notification).filter_by(categorie="escalation").all()
        assert len(notif) == 1
        assert notif[0].priorite == "haute"

    def test_scan_idempotent(self, db: Session):
        comp = _company(db)
        _user_with_role(db, comp.id)
        _policy(db, comp.id, [{"role": "CHEF_MAGASIN", "delai_heures": 1}])
        _ticket(db, comp.id, hours_ago=5)

        escalation_service.scan_company(db, comp.id)
        db.flush()
        res2 = escalation_service.scan_company(db, comp.id)
        db.flush()

        assert res2["escalades_creees"] == 0
        assert db.query(Escalation).count() == 1
        assert db.query(Notification).filter_by(categorie="escalation").count() == 1

    def test_paliers_cumules_multi_niveaux(self, db: Session):
        comp = _company(db)
        _user_with_role(db, comp.id, "CHEF_MAGASIN")
        _user_with_role(db, comp.id, "ADMIN")
        # palier1 a 1h, palier2 a 1h+10h=11h cumule
        _policy(db, comp.id,
                [{"role": "CHEF_MAGASIN", "delai_heures": 1},
                 {"role": "ADMIN", "delai_heures": 10}])
        _ticket(db, comp.id, hours_ago=20)

        res = escalation_service.scan_company(db, comp.id)
        db.flush()

        assert res["escalades_creees"] == 2
        escs = db.query(Escalation).order_by(Escalation.niveau).all()
        assert [e.niveau for e in escs] == [1, 2]
        assert escs[0].role_cible == "CHEF_MAGASIN"
        assert escs[1].role_cible == "ADMIN"

    def test_delai_non_atteint_pas_de_scan(self, db: Session):
        comp = _company(db)
        _policy(db, comp.id, [{"role": "CHEF_MAGASIN", "delai_heures": 48}])
        _ticket(db, comp.id, hours_ago=5)

        res = escalation_service.scan_company(db, comp.id)
        db.flush()

        assert res["escalades_creees"] == 0
        assert db.query(Escalation).count() == 0

    def test_seuil_severite(self, db: Session):
        comp = _company(db)
        _policy(db, comp.id, [{"role": "CHEF_MAGASIN", "delai_heures": 1}],
                severite_min="critique")
        _ticket(db, comp.id, hours_ago=5, priorite="normale")
        _ticket(db, comp.id, hours_ago=5, priorite="urgente")

        res = escalation_service.scan_company(db, comp.id)
        db.flush()

        # seul le ticket "urgente" (>= critique) declenche
        assert res["escalades_creees"] == 1

    def test_ticket_resolu_non_escalade(self, db: Session):
        comp = _company(db)
        _policy(db, comp.id, [{"role": "CHEF_MAGASIN", "delai_heures": 1}])
        _ticket(db, comp.id, hours_ago=50, statut="resolu")

        res = escalation_service.scan_company(db, comp.id)
        db.flush()
        assert res["escalades_creees"] == 0

    def test_install_default_policies_idempotent(self, db: Session):
        comp = _company(db)
        n1 = escalation_service.install_default_policies(db, comp.id)
        db.flush()
        n2 = escalation_service.install_default_policies(db, comp.id)
        db.flush()

        assert n1 == len(escalation_service.DEFAULT_POLICIES)
        assert n2 == 0

    def test_domaine_inconnu_ignore(self, db: Session):
        comp = _company(db)
        _policy(db, comp.id, [{"role": "X", "delai_heures": 1}], domaine="domaine_fictif")
        res = escalation_service.scan_company(db, comp.id)
        assert res["escalades_creees"] == 0
