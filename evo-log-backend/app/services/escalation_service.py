"""Moteur d'escalades generique.

Boucle : pour chaque ``EscalationPolicy`` active, on interroge le
"checker" du domaine (registre ``CHECKERS``) qui renvoie les entites
en retard. Pour chaque entite, on determine le palier courant atteint
(delais cumules depuis la date d'origine) et on materialise les
``Escalation`` manquantes - une notification in-app est emise vers les
utilisateurs actifs portant le ``role_cible`` du palier dans le tenant.

Idempotent : la contrainte unique (domaine, entite_type, entite_id,
niveau) garantit qu'un rejeu de scan ne duplique jamais une escalade.

Le scan tourne :
- en tache de fond periodique (``escalation_scan_loop`` dans app.main)
- a la demande via ``POST /api/v1/escalades/scan``
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Callable, Dict, Iterable, List, Optional

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.models.escalation import Escalation, EscalationPolicy

logger = logging.getLogger(__name__)

# Severites_ordonnees : indice de comparaison pour severite_min.
_SEVERITE_ORDER = {"basse": 0, "normale": 1, "haute": 2, "critique": 3,
                   "mortel": 4, "urgente": 3}


def _as_dt(value) -> Optional[datetime]:
    """Coerce une date/heure (datetime ou str ISO sqlite) en datetime naive."""
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=None) if value.tzinfo else value
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00")).replace(tzinfo=None)
    except (ValueError, TypeError):
        return None


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


# ---------------------------------------------------------------------------
# Checkers metier : chaque fonction recoit (db, company_id, seuil_date_time)
# et retourne des dicts {entite_id, reference, libelle, origine, severite}.
# ``origine`` = date de reference pour les delais (creation ou depassement).
# ---------------------------------------------------------------------------

def _check_support_tickets(db: Session, cid: int, since: datetime) -> Iterable[dict]:
    rows = db.execute(text(
        "SELECT id, reference, sujet, priorite, created_at FROM support_tickets "
        "WHERE company_id = :cid AND statut IN ('ouvert','en_cours') "
        "AND COALESCE(is_active,1) = 1"), {"cid": cid}).fetchall()
    return [{"entite_id": r[0], "reference": r[1], "libelle": r[2],
             "origine": r[4] or _utcnow(), "severite": r[3] or "normale"}
            for r in rows]


def _check_ordres_maintenance(db: Session, cid: int, since: datetime) -> Iterable[dict]:
    rows = db.execute(text(
        "SELECT id, numero_ordre, description, priorite, date_creation "
        "FROM ordres_maintenance "
        "WHERE company_id = :cid AND statut IN ('planifiee','en_cours','en_attente')"),
        {"cid": cid}).fetchall()
    sev_map = {"critique": "critique", "haute": "haute",
               "moyenne": "normale", "normale": "normale", "basse": "basse"}
    return [{"entite_id": r[0], "reference": r[1], "libelle": (r[2] or "")[:200],
             "origine": r[4] or _utcnow(),
             "severite": sev_map.get(str(r[3] or "").lower(), "normale")}
            for r in rows]


def _check_conges(db: Session, cid: int, since: datetime) -> Iterable[dict]:
    rows = db.execute(text(
        "SELECT id, employe_id, type_conge, date_demande FROM conges "
        "WHERE company_id = :cid AND statut = 'en_attente'"), {"cid": cid}).fetchall()
    return [{"entite_id": r[0], "reference": f"CONGE-{r[0]}",
             "libelle": f"Conge {r[2]} employe {r[1]}",
             "origine": r[3] or _utcnow(), "severite": "normale"}
            for r in rows]


def _check_accidents_travail(db: Session, cid: int, since: datetime) -> Iterable[dict]:
    rows = db.execute(text(
        "SELECT id, numero_accident, gravite, date_accident, created_at "
        "FROM accidents_travail "
        "WHERE company_id = :cid AND statut NOT IN ('cloture','rejete')"),
        {"cid": cid}).fetchall()
    sev_map = {"mortel": "mortel", "grave": "critique", "moyen": "haute", "leger": "normale"}
    return [{"entite_id": r[0], "reference": r[1],
             "libelle": f"Accident {r[1]} gravite {r[2] or '?'}",
             "origine": r[3] or r[4] or _utcnow(),
             "severite": sev_map.get(str(r[2] or "").lower(), "normale")}
            for r in rows]


CHECKERS: Dict[str, Callable[[Session, int, datetime], Iterable[dict]]] = {
    "support_ticket": _check_support_tickets,
    "ordre_maintenance": _check_ordres_maintenance,
    "conge": _check_conges,
    "accident_travail": _check_accidents_travail,
}


# ---------------------------------------------------------------------------
# Moteur
# ---------------------------------------------------------------------------

def _palier_deadline(origine: datetime, delai_cumule_heures: float) -> datetime:
    return origine + timedelta(hours=delai_cumule_heures)


def _users_for_role(db: Session, company_id: int, role_name: str) -> List[int]:
    """Ids des utilisateurs actifs du tenant portant ``role_name``."""
    rows = db.execute(text(
        "SELECT DISTINCT u.id FROM users u "
        "JOIN user_roles ur ON ur.user_id = u.id "
        "JOIN roles r ON r.id = ur.role_id "
        "WHERE u.company_id = :cid AND u.is_active = 1 AND r.name = :role"),
        {"cid": company_id, "role": role_name}).fetchall()
    return [r[0] for r in rows]


def _notify(db: Session, esc: Escalation, company_id: int) -> int:
    """Cree une notification in-app pour chaque utilisateur du role cible.
    Retourne le nombre de notifications emises."""
    from app.models.notifications import Notification

    user_ids = _users_for_role(db, company_id, esc.role_cible)
    if not user_ids:
        # Repli : les admins du tenant (role_level <= 1) si le role cible
        # n'a aucun titulaire - une escalade ne doit jamais mourir faute
        # de destinataire.
        user_ids = [r[0] for r in db.execute(text(
            "SELECT id FROM users WHERE company_id = :cid AND is_active = 1 "
            "AND (is_superuser = 1 OR role_level <= 1)"),
            {"cid": company_id}).fetchall()]
    now = _utcnow()
    titre = f"Escalade {esc.domaine} niveau {esc.niveau}"
    corps = (f"{esc.motif or esc.entite_type} - entite #{esc.entite_id}. "
             f"Action requise sous {_hours_left(esc)}.")
    count = 0
    for uid in user_ids:
        db.add(Notification(
            numero_notification=f"ESC-{esc.id}-{uid}-{esc.niveau}",
            destinataire_id=uid,
            type_canal="in_app",
            categorie="escalation",
            titre=titre[:200],
            corps=corps,
            donnees={"escalation_id": esc.id, "domaine": esc.domaine,
                     "entite_type": esc.entite_type, "entite_id": esc.entite_id,
                     "niveau": esc.niveau, "role_cible": esc.role_cible},
            priorite="critique" if esc.niveau >= 2 else "haute",
            statut="envoye",
            date_envoi=now,
            company_id=company_id,
        ))
        count += 1
    esc.notifie_le = now
    _queue_external_alert(db, esc, company_id, user_ids)
    return count


# Alertes externes (SMS/WhatsApp via webhook configure cote exploitant)
# en attente d'emission : accumulees pendant le scan, envoyees en une
# passe par ``flush_pending_alerts`` (appele par la boucle asyncio ou
# l'endpoint /scan). Sans ESCALATION_ALERT_WEBHOOK_URL, rien n'est envoye
# et rien n'est pretendu envoye.
_pending_alerts: List[dict] = []
_EXTERNAL_MIN_NIVEEAU = 2


def _queue_external_alert(db: Session, esc: Escalation, company_id: int,
                          user_ids: List[int]) -> None:
    """Prepare une alerte externe pour les escalades critiques (niveau >= 2).

    Recupere les telephones des destinataires ; les users sans telephone
    sont simplement exclus (le canal in-app les couvre deja).
    """
    if esc.niveau < _EXTERNAL_MIN_NIVEEAU or not user_ids:
        return
    rows = db.execute(text(
        "SELECT id, phone FROM users WHERE company_id = :cid AND is_active = 1 "
        "AND phone IS NOT NULL AND phone != ''"),
        {"cid": company_id}).fetchall()
    phones = {r[0]: r[1] for r in rows}
    recipients = [{"user_id": uid, "phone": phones[uid]}
                  for uid in user_ids if uid in phones]
    if not recipients:
        return
    _pending_alerts.append({
        "escalation_id": esc.id,
        "company_id": company_id,
        "domaine": esc.domaine,
        "niveau": esc.niveau,
        "role_cible": esc.role_cible,
        "motif": esc.motif,
        "entite_type": esc.entite_type,
        "entite_id": esc.entite_id,
        "recipients": recipients,
    })


def queue_external_alert(alert: dict) -> None:
    """Ajoute une alerte externe arbitraire au tampon d'emission.

    Point d'entree public pour les evenements metier hors escalades
    (ex. nantissement BGF) : le dict doit porter au moins ``domaine``,
    ``motif``, ``entite_type``, ``entite_id`` et ``recipients``
    (``[{user_id, phone}]``). L'emission reelle reste conditionnee a
    ESCALATION_ALERT_WEBHOOK_URL dans ``flush_pending_alerts`` - jamais
    de succes simule.
    """
    _pending_alerts.append(alert)


def flush_pending_alerts() -> dict:
    """Emet les alertes externes en attente vers ESCALATION_ALERT_WEBHOOK_URL.

    Un seul POST JSON par escalade : le webhook (passerelle SMS/WhatsApp
    configuree par l'exploitant) decide du routage. Retourne un resume
    honnete : ``non_configure`` si aucune URL n'est definie.
    """
    import json
    import urllib.request

    from app.core.config import settings

    url = (settings.ESCALATION_ALERT_WEBHOOK_URL or "").strip()
    if not url:
        _pending_alerts.clear()
        return {"status": "non_configure", "envoyees": 0, "echouees": 0}
    envoyees = echouees = 0
    while _pending_alerts:
        alert = _pending_alerts.pop(0)
        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(alert).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST")
            with urllib.request.urlopen(req, timeout=5) as resp:
                if 200 <= resp.status < 300:
                    envoyees += 1
                else:
                    echouees += 1
                    logger.warning("Escalade webhook %s -> HTTP %s", url, resp.status)
        except Exception as e:
            echouees += 1
            logger.error("Escalade webhook KO (%s): %s", url, e)
    return {"status": "envoye" if echouees == 0 else "partiel",
            "envoyees": envoyees, "echouees": echouees}


def _hours_left(esc: Escalation) -> str:
    if esc.deadline_at:
        # deadline_at est DateTime(timezone=True) : en PostgreSQL la valeur
        # relue est consciente alors que _utcnow() est naïf - _as_dt nivelle.
        deadline = _as_dt(esc.deadline_at) or esc.deadline_at
        delta = deadline - _utcnow()
        h = max(0, int(delta.total_seconds() // 3600))
        return f"{h}h" if h else "<1h"
    return "des que possible"


def _severity_ok(severite: str, seuil: str) -> bool:
    return _SEVERITE_ORDER.get((severite or "normale").lower(), 1) >= \
        _SEVERITE_ORDER.get((seuil or "normale").lower(), 1)


def scan_company(db: Session, company_id: int, now: Optional[datetime] = None) -> dict:
    """Scanne les policies du tenant (et les policies globales company_id NULL)
    et materialise les escalades dues. Retourne un resume."""
    now = now or _utcnow()
    policies = db.query(EscalationPolicy).filter(
        EscalationPolicy.actif.is_(True),
        (EscalationPolicy.company_id == company_id) |
        (EscalationPolicy.company_id.is_(None)),
    ).all()

    created = notified = skipped = 0
    for pol in policies:
        checker = CHECKERS.get(pol.domaine)
        if checker is None:
            logger.warning("Escalade: domaine inconnu '%s' (policy %s)", pol.domaine, pol.id)
            continue
        paliers = pol.paliers or []
        if not paliers:
            continue

        try:
            entites = list(checker(db, company_id, now))
        except Exception as e:  # un checker casse ne bloque pas les autres
            logger.error("Escalade checker '%s' KO company %s: %s", pol.domaine, company_id, e)
            continue

        for ent in entites:
            if not _severity_ok(ent.get("severite"), pol.severite_min or "normale"):
                skipped += 1
                continue
            origine = _as_dt(ent["origine"]) or now
            # Delai cumule par palier ; niveau atteint = nb de paliers dont
            # l'echeance est passee.
            cumul = 0.0
            niveau_atteint = 0
            for i, pal in enumerate(paliers, start=1):
                cumul += float(pal.get("delai_heures", 0) or 0)
                if now >= _palier_deadline(origine, cumul):
                    niveau_atteint = i
            if niveau_atteint == 0:
                continue

            for niveau in range(1, niveau_atteint + 1):
                pal = paliers[niveau - 1]
                role_cible = pal.get("role") or ""
                if not role_cible:
                    continue
                exists = db.query(Escalation).filter(
                    Escalation.domaine == pol.domaine,
                    Escalation.entite_type == pol.domaine,
                    Escalation.entite_id == ent["entite_id"],
                    Escalation.niveau == niveau,
                    Escalation.statut != "annulee",
                ).first()
                if exists:
                    continue
                cumul_i = sum(float(p.get("delai_heures", 0) or 0)
                              for p in paliers[:niveau])
                esc = Escalation(
                    company_id=company_id,
                    policy_id=pol.id,
                    domaine=pol.domaine,
                    entite_type=pol.domaine,
                    entite_id=ent["entite_id"],
                    niveau=niveau,
                    role_cible=role_cible,
                    motif=f"{ent.get('reference') or ent['entite_id']} - {ent.get('libelle') or ''}".strip(" -"),
                    statut="ouverte",
                    deadline_at=_palier_deadline(origine, cumul_i) + timedelta(hours=4),
                )
                db.add(esc)
                db.flush()
                _notify(db, esc, company_id)
                created += 1
                notified += 1

    return {"company_id": company_id, "policies": len(policies),
            "escalades_creees": created, "notifications": notified,
            "hors_seuil": skipped}


def scan_all(db: Session) -> List[dict]:
    """Scan multi-tenant : une passe par company_id distinct."""
    from app.core.tenant_context import bypass_tenant_filter

    with bypass_tenant_filter():
        cids = [r[0] for r in db.execute(text("SELECT id FROM companies")).fetchall()]
    resultats = []
    for cid in cids:
        resultats.append(scan_company(db, cid))
    return resultats


# ---------------------------------------------------------------------------
# Boucle periodique (appelee par app.main au startup)
# ---------------------------------------------------------------------------

async def escalation_scan_loop(interval_seconds: int = 900):
    """Tache asyncio : scan toutes les companies toutes les `interval_seconds`."""
    import asyncio
    from app.core.database import SessionLocal

    # Laisse l'app finir son startup avant la premiere passe.
    await asyncio.sleep(30)

    def _scan_once():
        db = SessionLocal()
        try:
            res = scan_all(db)
            db.commit()
            return res
        finally:
            db.close()

    while True:
        try:
            # Toute la passe (DB + checkers metier) tourne dans un thread :
            # les requêtes ne doivent jamais bloquer l'event loop.
            res = await asyncio.to_thread(_scan_once)
            # Alertes externes (webhook SMS/WhatsApp) : POST HTTP potentiellement
            # lent, lui aussi hors de l'event loop.
            await asyncio.to_thread(flush_pending_alerts)
            total = sum(r["escalades_creees"] for r in res)
            if total:
                logger.info("Escalades: %d creees sur %d tenants", total, len(res))
        except asyncio.CancelledError:
            raise
        except Exception as e:
            logger.error("Escalade scan loop erreur: %s", e)
        await asyncio.sleep(interval_seconds)


# ---------------------------------------------------------------------------
# Policies par defaut (jeu minimal coherent pour demarrer)
# ---------------------------------------------------------------------------

DEFAULT_POLICIES = [
    {
        "domaine": "support_ticket",
        "libelle": "Tickets support sans reponse",
        "severite_min": "normale",
        "paliers": [
            {"role": "SUPPORT_IT", "delai_heures": 4},
            {"role": "ADMIN", "delai_heures": 24},
        ],
    },
    {
        "domaine": "ordre_maintenance",
        "libelle": "Ordres de maintenance critiques non traites",
        "severite_min": "haute",
        "paliers": [
            {"role": "CHEF_MAINTENANCE", "delai_heures": 8},
            {"role": "CHEF_PARC", "delai_heures": 24},
        ],
    },
    {
        "domaine": "conge",
        "libelle": "Demandes de conge en attente d'approbation",
        "severite_min": "normale",
        "paliers": [
            {"role": "CHEF_PERSONNEL", "delai_heures": 24},
            {"role": "ADMIN", "delai_heures": 72},
        ],
    },
    {
        "domaine": "accident_travail",
        "libelle": "Accidents du travail non instruits",
        "severite_min": "haute",
        "paliers": [
            {"role": "QHSE", "delai_heures": 4},
            {"role": "RESPONSABLE_QHSE", "delai_heures": 24},
            {"role": "ADMIN", "delai_heures": 72},
        ],
    },
]


def install_default_policies(db: Session, company_id: int) -> int:
    """Installe les policies par defaut pour un tenant (idempotent)."""
    created = 0
    for spec in DEFAULT_POLICIES:
        exists = db.query(EscalationPolicy).filter(
            EscalationPolicy.company_id == company_id,
            EscalationPolicy.domaine == spec["domaine"]).first()
        if exists:
            continue
        db.add(EscalationPolicy(company_id=company_id, **spec))
        created += 1
    return created
