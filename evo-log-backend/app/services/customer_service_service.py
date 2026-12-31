"""Customer Service - demandes de retrait client (magasinage/acconage).

Logique du workflow « blocage-déblocage » :

- Toute demande arrive ``bloquee`` : visible par le magasinier mais
  NON executable tant que le customer service n'a pas verifie la
  solvabilite du client (« en regle » = aucune facture impayee).
- ``valider`` exige la solvabilite ; ``executer`` exige ``validee`` et
  produit le bon de livraison avec cases de signature multi-parties.
- ``verifier_client_en_regle`` lit les DEUX tables de facturation
  (``factures`` et ``factures_ohada``) - jamais de verdict invente.
"""
import json
import math
import random
import string
from datetime import date, datetime
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.models.customer_service import (
    DemandeRetrait, DemandeTransport,
    RETRAIT_BLOQUEE, RETRAIT_VALIDEE, RETRAIT_EXECUTEE,
    RETRAIT_REJETEE, RETRAIT_ANNULEE, SIGNATURES_BON_DE_LIVRAISON,
    TRANSPORT_SOUMISE, TRANSPORT_TARIFEE, TRANSPORT_CONFIRMEE,
    TRANSPORT_ANNULEE, TRANSPORT_REFUSEE,
    Nantissement, NANTISSEMENT_ACTIF, NANTISSEMENT_LEVE,
    CSAction,
    Reclamation, RECL_DECLAREE, RECL_EN_INSTRUCTION, RECL_RESOLUE,
    RECL_CLOTUREE, RECL_REFUSEE, RECL_TYPES, RECL_GRAVITES,
)
from app.models.tiers import Client
from app.models.magasin import Article, Entrepot
from app.models.acconage import Navire, Escale
from app.models.finance import Facture, FactureStatus
from app.models.finance_ohada import FactureNew
from app.models.transport import Mission, MissionStatus
from app.models.user import User


def _ref(prefix: str) -> str:
    suffix = "".join(random.choices(string.ascii_uppercase + string.digits, k=6))
    return f"{prefix}-{date.today().strftime('%Y%m%d')}-{suffix}"


def _json_loads(raw: Optional[str], defaut: Any) -> Any:
    if not raw:
        return defaut
    try:
        return json.loads(raw)
    except (TypeError, json.JSONDecodeError):
        return defaut


def _json_dumps(obj: Any) -> str:
    return json.dumps(obj, ensure_ascii=False, default=str)


def _journaliser(
    db: Session, entite, *, action: str,
    user: Optional[User] = None, details: Optional[Dict[str, Any]] = None,
) -> None:
    """Ajoute une ligne au journal customer service (meme transaction que
    la transition - jamais de commit separe, l'historique ne peut pas
    diverger de l'etat du dossier)."""
    entite_type = {
        "demandes_retrait": "demande_retrait",
        "demandes_transport": "demande_transport",
        "reclamations": "reclamation",
        "nantissements": "nantissement",
    }.get(getattr(getattr(entite, "__table__", None), "name", ""), "inconnu")
    db.add(CSAction(
        company_id=getattr(entite, "company_id", None),
        entite_type=entite_type,
        entite_id=entite.id,
        reference=getattr(entite, "reference", None),
        action=action,
        details=_json_dumps(details) if details else None,
        user_id=getattr(user, "id", None),
    ))


def _ids_users_par_roles(db: Session, company_id: int, roles) -> List[int]:
    """Ids des utilisateurs actifs du tenant portant l'un des roles donnes."""
    from sqlalchemy import text
    user_ids: List[int] = []
    for role in roles:
        rows = db.execute(text(
            "SELECT DISTINCT u.id FROM users u "
            "JOIN user_roles ur ON ur.user_id = u.id "
            "JOIN roles r ON r.id = ur.role_id "
            "WHERE u.company_id = :cid AND u.is_active = 1 "
            "AND r.name = :role"),
            {"cid": company_id, "role": role}).fetchall()
        user_ids.extend(r[0] for r in rows)
    return user_ids


class CustomerServiceError(Exception):
    """Erreur metier customer service (renvoyee en 400 par le routeur)."""


class CustomerServiceService:
    """Demandes de retrait client : creation, solvabilite, validation,
    execution et bon de livraison."""

 # ------------------------------------------------------------------
 # Solvabilite (« client en regle »)
 # ------------------------------------------------------------------
    @staticmethod
    def verifier_client_en_regle(db: Session, client_id: int) -> Dict[str, Any]:
        """Verifie que le client n'a aucune facture impayee.

        Lit les deux tables de facturation reelles :
        - ``factures`` (FactureStatus : emise / payee_partiellement /
          retard = impayee) ;
        - ``factures_ohada`` (FactureNew : solde_restant > 0 ou statut
          non solde).
        Retourne le detail des impayes - jamais un booleen sans preuve.
        """
        impayes: List[Dict[str, Any]] = []
        montant_du = 0.0

        for f in db.query(Facture).filter(Facture.client_id == client_id).all():
            st = getattr(f.statut, "value", f.statut)
            if st in (
                FactureStatus.EMISE.value, FactureStatus.PAYEE_PARTIELLEMENT.value,
                FactureStatus.RETARD.value,
            ):
                impayes.append({
                    "table": "factures",
                    "numero": f.numero_facture,
                    "statut": st,
                    "montant_ttc": float(f.montant_ttc or 0),
                })
                montant_du += float(f.montant_ttc or 0)

        for f in db.query(FactureNew).filter(FactureNew.client_id == client_id).all():
            st = (f.statut or "").lower()
            solde = float(f.solde_restant or 0)
            if st not in ("payee", "annulee", "brouillon") and (solde > 0 or st in ("emise", "payee_partiel", "retard")):
                impayes.append({
                    "table": "factures_ohada",
                    "numero": f.numero_facture,
                    "statut": st,
                    "montant_ttc": float(f.montant_ttc or 0),
                    "solde_restant": solde,
                })
                montant_du += solde if solde > 0 else float(f.montant_ttc or 0)

        return {
            "client_id": client_id,
            "en_regle": len(impayes) == 0,
            "nb_factures_impayees": len(impayes),
            "montant_du": round(montant_du, 2),
            "factures_impayees": impayes,
        }

 # ------------------------------------------------------------------
 # Creation
 # ------------------------------------------------------------------
    @staticmethod
    def creer_demande(
        db: Session,
        *,
        client_id: int,
        article_id: int,
        quantite: float,
        entrepot_id: Optional[int] = None,
        unite: str = "sacs",
        conditionnement: Optional[str] = None,
        navire_id: Optional[int] = None,
        escale_id: Optional[int] = None,
        use_camions_societe: bool = False,
        vehicules: Optional[List[Dict[str, Any]]] = None,
        canal: str = "customer_service",
        notes: Optional[str] = None,
        user: Optional[User] = None,
    ) -> DemandeRetrait:
        """Cree une demande de retrait, toujours entree ``bloquee``.

        Le client via le portail B2B ou le customer service en direct
        saisissent la meme forme ; dans les deux cas la commande est une
        proforma tant que le CS n'a pas verifie la solvabilite.
        """
        if not client_id or not article_id:
            raise CustomerServiceError("client_id et article_id sont requis.")
        if quantite is None or float(quantite) <= 0:
            raise CustomerServiceError("La quantite doit etre strictement positive.")

        client = db.query(Client).filter(Client.id == client_id).first()
        if not client:
            raise CustomerServiceError(f"Client {client_id} introuvable.")
        article = db.query(Article).filter(Article.id == article_id).first()
        if not article:
            raise CustomerServiceError(f"Article {article_id} introuvable (code article inconnu).")
        if entrepot_id and not db.query(Entrepot).filter(Entrepot.id == entrepot_id).first():
            raise CustomerServiceError(f"Entrepot {entrepot_id} introuvable.")
        if navire_id and not db.query(Navire).filter(Navire.id == navire_id).first():
            raise CustomerServiceError(f"Navire {navire_id} introuvable.")
        if escale_id and not db.query(Escale).filter(Escale.id == escale_id).first():
            raise CustomerServiceError(f"Escale {escale_id} introuvable.")

        vehicules_json = None
        if vehicules:
            nettoyes = [
                {"matricule": str(v.get("matricule") or "").strip(),
                 "type": str(v.get("type") or "camion"),
                 "quantite": v.get("quantite")}
                for v in vehicules
                if str(v.get("matricule") or "").strip()
            ]
            if nettoyes:
                vehicules_json = _json_dumps(nettoyes)

        d = DemandeRetrait(
            reference=_ref("RET"),
            client_id=client_id,
            article_id=article_id,
            quantite=float(quantite),
            unite=(unite or "sacs")[:20],
            conditionnement=conditionnement,
            entrepot_id=entrepot_id,
            navire_id=navire_id,
            escale_id=escale_id,
            use_camions_societe=bool(use_camions_societe),
            vehicules=vehicules_json,
            canal=canal,
            statut=RETRAIT_BLOQUEE,
            demande_par=getattr(user, "id", None),
            notes=notes,
        )
        db.add(d)
        db.flush()
        _journaliser(db, d, action="cree", user=user,
                     details={"canal": canal, "quantite": float(quantite),
                              "client_id": client_id, "article_id": article_id})
        db.commit()
        db.refresh(d)
        CustomerServiceService._notifier_departements(
            db, d, client=client, article=article)
        return d

 # ------------------------------------------------------------------
 # Notifications multi-departements (transcript : une demande B2B
 # « notifie directement chaque departement » - magasin, transport,
 # comptabilite - et le customer service doit la traiter).
 # ------------------------------------------------------------------
    @staticmethod
    def _notifier_departements(
        db: Session, d: DemandeRetrait, *, client: Client, article: Article,
    ) -> int:
        """Cree les notifications in-app par departement concerne.

        - magasin (CHEF_MAGASIN, MAGASINIER) : toujours - la commande est
          bloquee, visible mais non executable en attendant le CS.
        - transport (CHEF_PARC, DISPATCHER) : seulement si des matricules
          sont declares ou si le client veut les camions de la societe.
        - comptabilite (CHEF_COMPTABLE, COMPTABLE) : transaction en cours.
        - customer service (RESPONSABLE_COMMERCIAL) : seulement pour les
          demandes arrivees par le portail B2B (canal != customer_service),
          qui attendent un traitement CS.

        Best-effort : la demande est deja commitee, un echec de
        notification ne doit pas remonter en erreur metier.
        """
        import logging
        from app.models.notifications import Notification

        company_id = getattr(d, "company_id", None) or getattr(client, "company_id", None)
        if not company_id:
            return 0

        vehicules = _json_loads(d.vehicules, []) or []
        nb_vehicules = len(vehicules) if isinstance(vehicules, list) else 0

        cibles: List[tuple] = [
            ("magasin", "Commande de retrait bloquee",
             "En attente de validation customer service - visible, non executable.",
             ("CHEF_MAGASIN", "MAGASINIER")),
            ("comptabilite", "Transaction magasin en cours",
             "Retrait client a traiter - verifier la situation comptable.",
             ("CHEF_COMPTABLE", "COMPTABLE")),
        ]
        if d.use_camions_societe or nb_vehicules:
            cibles.append((
                "transport", "Vehicules a apprêter pour un retrait",
                "Matricules declares - preparer le chargement.",
                ("CHEF_PARC", "DISPATCHER")))
        if (d.canal or "customer_service") != "customer_service":
            cibles.append((
                "customer_service", "Demande B2B a traiter",
                "Proforma client recue via le portail - verifier la solvabilite puis valider.",
                ("RESPONSABLE_COMMERCIAL",)))

        client_nom = getattr(client, "name", None) or getattr(client, "nom", None) or f"client {client.id}"
        article_nom = getattr(article, "designation", None) or getattr(article, "code", None) or f"article {article.id}"
        corps_base = (
            f"{d.reference} - {client_nom} : {float(d.quantite):g} {d.unite or ''} "
            f"de {article_nom}"
            + (f", {nb_vehicules} vehicule(s)" if nb_vehicules else "")
            + ".")

        nb_notifs = 0
        now = datetime.utcnow()
        try:
            for departement, titre, consigne, roles in cibles:
                for uid in set(_ids_users_par_roles(db, company_id, roles)):
                    db.add(Notification(
                        numero_notification=f"DR-{d.id}-{uid}-{departement}",
                        destinataire_id=uid,
                        type_canal="in_app",
                        categorie="customer_service",
                        titre=f"{titre} - {d.reference}"[:200],
                        corps=f"{corps_base} {consigne}"[:2000],
                        donnees={
                            "demande_id": d.id, "reference": d.reference,
                            "departement": departement, "canal": d.canal,
                            "statut": d.statut,
                        },
                        priorite="haute",
                        statut="envoye",
                        date_envoi=now,
                        company_id=company_id,
                    ))
                    nb_notifs += 1
            db.commit()
        except Exception:
            db.rollback()
            logging.getLogger(__name__).warning(
                "Notification departements impossible pour %s", d.reference,
                exc_info=True)
            return 0
        return nb_notifs

 # ------------------------------------------------------------------
 # Consultation (tableau magasin : code article / client / matricules /
 # tonnage / quantite en sacs)
 # ------------------------------------------------------------------
    @staticmethod
    def _to_dict(d: DemandeRetrait) -> Dict[str, Any]:
        return {
            "id": d.id,
            "reference": d.reference,
            "client_id": d.client_id,
            "client_nom": d.client.name if d.client else None,
            "article_id": d.article_id,
            "code_article": d.article.code if d.article else None,
            "produit": d.article.designation if d.article else None,
            "quantite": float(d.quantite or 0),
            "unite": d.unite,
            "conditionnement": d.conditionnement,
            "poids_unitaire_kg": float(d.article.poids_kg) if d.article and d.article.poids_kg else None,
            "entrepot_id": d.entrepot_id,
            "entrepot_nom": d.entrepot.nom if d.entrepot else None,
            "navire_id": d.navire_id,
            "navire_nom": d.navire.nom if d.navire else None,
            "escale_id": d.escale_id,
            "use_camions_societe": bool(d.use_camions_societe),
            "vehicules": _json_loads(d.vehicules, []),
            "assigne_a": d.assigne_a,
            "assigne_nom": (d.assigne.full_name or d.assigne.username) if d.assigne else None,
            "matricules": [v.get("matricule") for v in _json_loads(d.vehicules, []) if v.get("matricule")],
            "canal": d.canal,
            "statut": d.statut,
            "date_demande": d.date_demande.isoformat() if d.date_demande else None,
            "valide_par": d.valide_par,
            "date_validation": d.date_validation.isoformat() if d.date_validation else None,
            "motif_validation": d.motif_validation,
            "motif_rejet": d.motif_rejet,
            "execute_par": d.execute_par,
            "date_execution": d.date_execution.isoformat() if d.date_execution else None,
            "reference_bon": d.reference_bon,
            "bon_livraison": _json_loads(d.bon_livraison, None),
            "signatures": _json_loads(d.signatures, {}),
            "notes": d.notes,
            "executable": d.statut == RETRAIT_VALIDEE,
        }

    @staticmethod
    def lister(
        db: Session,
        *,
        code_article: Optional[str] = None,
        date_debut: Optional[date] = None,
        date_fin: Optional[date] = None,
        navire_id: Optional[int] = None,
        statut: Optional[str] = None,
        client_id: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        """Liste les demandes avec les filtres du besoin metier :
        code article (obligatoire cote UI), plage de dates optionnelle
        (absente = toutes dates), navire optionnel (absent = tous)."""
        q = db.query(DemandeRetrait)
        if code_article:
            q = q.join(Article, DemandeRetrait.article_id == Article.id).filter(
                Article.code.ilike(f"%{code_article}%"))
        if navire_id is not None:
            q = q.filter(DemandeRetrait.navire_id == navire_id)
        if client_id is not None:
            q = q.filter(DemandeRetrait.client_id == client_id)
        if statut:
            q = q.filter(DemandeRetrait.statut == statut)
        if date_debut:
            q = q.filter(DemandeRetrait.date_demande >= datetime.combine(date_debut, datetime.min.time()))
        if date_fin:
            q = q.filter(DemandeRetrait.date_demande <= datetime.combine(date_fin, datetime.max.time()))

        rows = q.order_by(DemandeRetrait.date_demande.desc()).all()
        return [CustomerServiceService._to_dict(d) for d in rows]

    @staticmethod
    def detail(db: Session, demande_id: int) -> Optional[Dict[str, Any]]:
        d = db.query(DemandeRetrait).filter(DemandeRetrait.id == demande_id).first()
        return CustomerServiceService._to_dict(d) if d else None

    @staticmethod
    def assigner(
        db: Session, demande_id: int, *, assigne_a: Optional[int],
        user: User,
    ) -> Dict[str, Any]:
        """Assigne (ou desassigne avec None) le dossier a un agent CS."""
        d = CustomerServiceService._get(db, demande_id)
        if assigne_a is not None:
            cible = db.query(User).filter(User.id == assigne_a).first()
            if not cible:
                raise CustomerServiceError(f"Utilisateur {assigne_a} introuvable.")
            if (getattr(d, "company_id", None) and getattr(cible, "company_id", None)
                    and cible.company_id != d.company_id):
                raise CustomerServiceError("L'agent assigne doit appartenir a la meme entreprise.")
        ancien = d.assigne_a
        d.assigne_a = assigne_a
        _journaliser(db, d, action="assignee", user=user,
                     details={"de": ancien, "vers": assigne_a})
        db.commit()
        db.refresh(d)
        return CustomerServiceService._to_dict(d)

 # ------------------------------------------------------------------
 # Journal d'audit (commun a tous les dossiers CS)
 # ------------------------------------------------------------------
    @staticmethod
    def historique(db: Session, entite_type: str, entite_id: int) -> List[Dict[str, Any]]:
        """Timeline immuable du dossier : qui a fait quoi et quand."""
        rows = (db.query(CSAction)
                .filter(CSAction.entite_type == entite_type,
                        CSAction.entite_id == entite_id)
                .order_by(CSAction.created_at.asc(), CSAction.id.asc()).all())
        return [{
            "id": a.id,
            "action": a.action,
            "reference": a.reference,
            "details": _json_loads(a.details, None),
            "user_id": a.user_id,
            "user_nom": (a.user.full_name or a.user.username) if a.user else None,
            "created_at": a.created_at.isoformat() if a.created_at else None,
        } for a in rows]

 # ------------------------------------------------------------------
 # Validation / rejet (customer service)
 # ------------------------------------------------------------------
    @staticmethod
    def _get(db: Session, demande_id: int) -> DemandeRetrait:
        d = db.query(DemandeRetrait).filter(DemandeRetrait.id == demande_id).first()
        if not d:
            raise CustomerServiceError(f"Demande {demande_id} introuvable.")
        return d

    @staticmethod
    def valider(db: Session, demande_id: int, *, user: User, motif: Optional[str] = None) -> Dict[str, Any]:
        """Le customer service verifie la solvabilite puis debloque."""
        d = CustomerServiceService._get(db, demande_id)
        if d.statut != RETRAIT_BLOQUEE:
            raise CustomerServiceError(f"Seule une demande « bloquee » peut etre validee (statut actuel : {d.statut}).")

        regle = CustomerServiceService.verifier_client_en_regle(db, d.client_id)
        if not regle["en_regle"]:
            raise CustomerServiceError(
                f"Client non en regle : {regle['nb_factures_impayees']} facture(s) "
                f"impayee(s), montant du {regle['montant_du']} XAF. "
                "La commande reste bloquee."
            )

        d.statut = RETRAIT_VALIDEE
        d.valide_par = user.id
        d.date_validation = datetime.utcnow()
        d.motif_validation = motif
        _journaliser(db, d, action="validee", user=user,
                     details={"motif": motif})
        db.commit()
        db.refresh(d)
        return CustomerServiceService._to_dict(d)

    @staticmethod
    def rejeter(db: Session, demande_id: int, *, user: User, motif: str) -> Dict[str, Any]:
        d = CustomerServiceService._get(db, demande_id)
        if d.statut not in (RETRAIT_BLOQUEE, RETRAIT_VALIDEE):
            raise CustomerServiceError(f"Statut {d.statut} non rejetable.")
        if not motif:
            raise CustomerServiceError("Un motif de rejet est obligatoire.")
        d.statut = RETRAIT_REJETEE
        d.rejete_par = user.id
        d.date_rejet = datetime.utcnow()
        d.motif_rejet = motif
        _journaliser(db, d, action="rejetee", user=user,
                     details={"motif": motif})
        db.commit()
        db.refresh(d)
        return CustomerServiceService._to_dict(d)

    @staticmethod
    def annuler(db: Session, demande_id: int, *, user: User, motif: Optional[str] = None) -> Dict[str, Any]:
        d = CustomerServiceService._get(db, demande_id)
        if d.statut in (RETRAIT_EXECUTEE, RETRAIT_REJETEE, RETRAIT_ANNULEE):
            raise CustomerServiceError(f"Une demande « {d.statut} » ne peut plus etre annulee.")
        d.statut = RETRAIT_ANNULEE
        d.motif_rejet = motif or d.motif_rejet
        d.rejete_par = user.id
        d.date_rejet = datetime.utcnow()
        _journaliser(db, d, action="annulee", user=user,
                     details={"motif": motif})
        db.commit()
        db.refresh(d)
        return CustomerServiceService._to_dict(d)

 # ------------------------------------------------------------------
 # Execution : bon de livraison multi-signataires
 # ------------------------------------------------------------------
    @staticmethod
    def _verifier_pas_nantie(db: Session, d: DemandeRetrait) -> None:
        """Bloque l'execution si la quantite demandee porte sur de la
        marchandise nantie (tierce detention / financement BGF).

        Regle : la quantite nantie est gelee dans le silo, elle ne peut
        pas sortir au profit du client. Quand une ligne ``stocks`` existe
        pour (code_article, entrepot), le prelevable = disponible -
        nanti ; sans ligne de stock, on ne bloque que si la quantite
        demandee est entierement couverte par le nantissement (honnête :
        on ne bloque pas sur une donnee absente).
        """
        if not d.article_id or not d.article:
            return
        code = d.article.code
        if not code:
            return
        company_id = getattr(d, "company_id", None) or getattr(d.client, "company_id", None)
        from sqlalchemy import or_

        q = db.query(Nantissement).filter(
            Nantissement.code_article == code,
            Nantissement.statut == NANTISSEMENT_ACTIF)
        if d.entrepot_id is not None:
            q = q.filter(or_(
                Nantissement.entrepot_id == d.entrepot_id,
                Nantissement.entrepot_id.is_(None)))
        if company_id:
            q = q.filter(Nantissement.company_id == company_id)
        nantie = sum(float(n.quantite_nantie or 0) for n in q.all())
        if nantie <= 0:
            return

        from app.models.magasin import Stock
        stock_query = db.query(Stock).filter(
            Stock.code_article == code,
            Stock.is_active == True,  # noqa: E712
        )
        if d.entrepot_id is not None:
            stock_query = stock_query.filter(Stock.entrepot_id == d.entrepot_id)
        stocks = stock_query.all()
        demande = float(d.quantite or 0)
        dispo = sum(float(stock.quantite_disponible or 0) for stock in stocks)
        prelevable = max(0.0, dispo - nantie)
        if demande > prelevable:
            raise CustomerServiceError(
                f"Execution refusee : {nantie:g} {d.unite or ''} de {code} "
                f"sont nantis (tierce detention / financement). "
                f"Prelevable hors-nantissement : {prelevable:g}.")

    @staticmethod
    def executer(db: Session, demande_id: int, *, user: User) -> Dict[str, Any]:
        """Execute la commande validee : genere le bon de livraison.

        Le BL est pre-rempli (client, article, quantite, entrepot, navire,
        vehicules/matricules) ; les cases de signature multi-parties sont
        vides et se remplissent via ``signer``.
        """
        d = CustomerServiceService._get(db, demande_id)
        if d.statut != RETRAIT_VALIDEE:
            raise CustomerServiceError(
                f"La commande n'est pas executable (statut : {d.statut}). "
                "Le customer service doit d'abord la valider."
            )
        CustomerServiceService._verifier_pas_nantie(db, d)

        vehicules = _json_loads(d.vehicules, [])
        signatures = {role: {"nom": None, "date": None} for role in SIGNATURES_BON_DE_LIVRAISON}

        bon = {
            "reference": _ref("BL"),
            "demande_retrait_id": d.id,
            "demande_reference": d.reference,
            "client": d.client.name if d.client else None,
            "client_id": d.client_id,
            "article": {
                "code": d.article.code if d.article else None,
                "designation": d.article.designation if d.article else None,
                "conditionnement": d.conditionnement,
            },
            "quantite": float(d.quantite or 0),
            "unite": d.unite,
            "poids_unitaire_kg": float(d.article.poids_kg) if d.article and d.article.poids_kg else None,
            "entrepot": d.entrepot.nom if d.entrepot else None,
            "entrepot_id": d.entrepot_id,
            "navire": d.navire.nom if d.navire else None,
            "navire_id": d.navire_id,
            "use_camions_societe": bool(d.use_camions_societe),
            "vehicules": vehicules,
            "matricules": [v.get("matricule") for v in vehicules if v.get("matricule")],
            "signatures": signatures,
            "date_emission": datetime.utcnow().isoformat(),
        }

        d.statut = RETRAIT_EXECUTEE
        d.execute_par = user.id
        d.date_execution = datetime.utcnow()
        d.reference_bon = bon["reference"]
        d.bon_livraison = _json_dumps(bon)
        d.signatures = _json_dumps(signatures)
        _journaliser(db, d, action="executee", user=user,
                     details={"reference_bon": bon["reference"]})
        db.commit()
        db.refresh(d)
        return CustomerServiceService._to_dict(d)

    @staticmethod
    def signer(
        db: Session,
        demande_id: int,
        *,
        role: str,
        nom_signataire: str,
        user: User,
    ) -> Dict[str, Any]:
        """Enregistre une signature sur le bon de livraison.

        ``role`` doit appartenir aux roles prevus (representant_client,
        assureur_client, representant_fournisseur, representant_societe,
        inspecteur_sgs, assureur_marchandise). Une signature deja posee
        n'est pas ecrasee sans ``remplacer=True``.
        """
        if role not in SIGNATURES_BON_DE_LIVRAISON:
            raise CustomerServiceError(
                f"Role de signature inconnu : {role}. "
                f"Roles prevus : {', '.join(SIGNATURES_BON_DE_LIVRAISON)}"
            )
        if not nom_signataire or not nom_signataire.strip():
            raise CustomerServiceError("Le nom du signataire est obligatoire.")

        d = CustomerServiceService._get(db, demande_id)
        if d.statut != RETRAIT_EXECUTEE or not d.signatures:
            raise CustomerServiceError("Aucun bon de livraison a signer sur cette demande.")

        sigs = _json_loads(d.signatures, {})
        if sigs.get(role, {}).get("nom"):
            raise CustomerServiceError(f"Le role « {role} » est deja signe.")

        sigs[role] = {"nom": nom_signataire.strip(), "date": datetime.utcnow().isoformat()}
        d.signatures = _json_dumps(sigs)
        # Propager dans le BL embarque pour l'impression.
        if d.bon_livraison:
            bon = _json_loads(d.bon_livraison, {})
            bon.setdefault("signatures", {})[role] = sigs[role]
            d.bon_livraison = _json_dumps(bon)
        _journaliser(db, d, action="signee", user=user,
                     details={"role": role, "nom_signataire": nom_signataire.strip()})
        db.commit()
        db.refresh(d)
        return CustomerServiceService._to_dict(d)


class DemandeTransportError(Exception):
    """Erreur metier demande de transport (renvoyee en 400 par le routeur)."""


class DemandeTransportService:
    """Demandes de transport client (besoin : nb camions, destination,
    periode). Le customer service cause avec le client puis tarife ;
    le systeme n'invente jamais de prix."""

    @staticmethod
    def creer_demande(
        db: Session,
        *,
        client_id: int,
        nb_camions: Optional[int] = None,
        type_camion: Optional[str] = None,
        origine: Optional[str] = None,
        destination: Optional[str] = None,
        point_dechargement: Optional[str] = None,
        date_debut: Optional[date] = None,
        date_fin: Optional[date] = None,
        article_id: Optional[int] = None,
        quantite: Optional[float] = None,
        unite: str = "sacs",
        tonnage: Optional[float] = None,
        canal: str = "customer_service",
        notes: Optional[str] = None,
        user: Optional[User] = None,
    ) -> DemandeTransport:
        """Cree une demande de transport, toujours ``soumise`` et SANS prix."""
        if not client_id:
            raise DemandeTransportError("client_id est requis.")
        client = db.query(Client).filter(Client.id == client_id).first()
        if not client:
            raise DemandeTransportError(f"Client {client_id} introuvable.")
        if article_id:
            if not db.query(Article).filter(Article.id == article_id).first():
                raise DemandeTransportError(f"Article {article_id} introuvable.")
        if nb_camions is not None and nb_camions <= 0:
            raise DemandeTransportError("Le nombre de camions doit etre positif.")
        if date_debut and date_fin and date_fin < date_debut:
            raise DemandeTransportError(
                "La date de fin ne peut pas preceder la date de debut.")
        for label, value in (("quantite", quantite), ("tonnage", tonnage)):
            if value is not None:
                try:
                    numeric_value = float(value)
                except (TypeError, ValueError):
                    numeric_value = float("nan")
                if not math.isfinite(numeric_value) or numeric_value <= 0:
                    raise DemandeTransportError(
                        f"{label} doit etre une valeur finie strictement positive.")
        if not any([nb_camions, origine, destination, article_id, tonnage]):
            raise DemandeTransportError(
                "Decrivez le besoin : camions, origine/destination, marchandise ou tonnage.")

        d = DemandeTransport(
            reference=_ref("TR"),
            client_id=client_id,
            article_id=article_id,
            quantite=float(quantite) if quantite is not None else None,
            unite=(unite or "sacs")[:20],
            tonnage=float(tonnage) if tonnage is not None else None,
            nb_camions=nb_camions,
            type_camion=(type_camion or "")[:50] or None,
            origine=(origine or "")[:200] or None,
            destination=(destination or "")[:200] or None,
            point_dechargement=(point_dechargement or "")[:200] or None,
            date_debut=date_debut,
            date_fin=date_fin,
            canal=canal or "customer_service",
            statut=TRANSPORT_SOUMISE,
            demande_par=getattr(user, "id", None),
            notes=notes,
        )
        db.add(d)
        db.flush()
        _journaliser(db, d, action="cree", user=user,
                     details={"canal": canal, "nb_camions": nb_camions,
                              "client_id": client_id})
        db.commit()
        db.refresh(d)
        DemandeTransportService._notifier(db, d, client)
        return d

    @staticmethod
    def _notifier(db: Session, d: DemandeTransport, client: Client) -> int:
        """Notifie le departement transport (planifier) et le CS pour les
        demandes B2B. Best-effort : la demande est deja commitee."""
        import logging
        from app.models.notifications import Notification

        company_id = getattr(d, "company_id", None) or getattr(client, "company_id", None)
        if not company_id:
            return 0
        client_nom = getattr(client, "name", None) or f"client {client.id}"
        corps = (f"{d.reference} - {client_nom} : "
                 f"{d.nb_camions or '?'} camion(s)"
                 + (f" {d.type_camion}" if d.type_camion else "")
                 + (f" {d.origine} -> {d.destination}" if d.origine or d.destination else "")
                 + ".")
        cibles = [("transport", "Besoin de transport a planifier",
                   "Demande soumise - causser le forfait avec le client.",
                   ("CHEF_PARC", "DISPATCHER"))]
        if (d.canal or "customer_service") != "customer_service":
            cibles.append(("customer_service", "Demande de transport B2B a traiter",
                           "Proforma client - tarifer puis confirmer.",
                           ("RESPONSABLE_COMMERCIAL",)))
        nb = 0
        now = datetime.utcnow()
        try:
            for departement, titre, consigne, roles in cibles:
                for uid in set(_ids_users_par_roles(db, company_id, roles)):
                    db.add(Notification(
                        numero_notification=f"DT-{d.id}-{uid}-{departement}",
                        destinataire_id=uid,
                        type_canal="in_app",
                        categorie="customer_service",
                        titre=f"{titre} - {d.reference}"[:200],
                        corps=f"{corps} {consigne}"[:2000],
                        donnees={"demande_transport_id": d.id,
                                 "reference": d.reference,
                                 "departement": departement, "canal": d.canal},
                        priorite="haute", statut="envoye",
                        date_envoi=now, company_id=company_id))
                    nb += 1
            db.commit()
        except Exception:
            db.rollback()
            logging.getLogger(__name__).warning(
                "Notification transport impossible pour %s", d.reference,
                exc_info=True)
            return 0
        return nb

 # ------------------------------------------------------------------
 # Cycle de vie
 # ------------------------------------------------------------------
    @staticmethod
    def _get(db: Session, demande_id: int) -> DemandeTransport:
        d = db.query(DemandeTransport).filter(DemandeTransport.id == demande_id).first()
        if not d:
            raise DemandeTransportError(f"Demande de transport {demande_id} introuvable.")
        return d

    @staticmethod
    def tarifer(
        db: Session, demande_id: int, *, user: User,
        prix_forfait: float, mode_tarif: str = "forfait",
        motif: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Le CS fixe le prix (forfait) apres avoir cause avec le client.
        Aucun tarif n'est produit automatiquement."""
        try:
            prix = float(prix_forfait)
        except (TypeError, ValueError):
            prix = float("nan")
        if not math.isfinite(prix) or prix < 0:
            raise DemandeTransportError("Le prix forfait doit etre positif ou nul.")
        if mode_tarif not in ("forfait", "au_km", "a_justifier"):
            raise DemandeTransportError(f"Mode de tarif invalide : {mode_tarif}")
        d = DemandeTransportService._get(db, demande_id)
        if d.statut != TRANSPORT_SOUMISE:
            raise DemandeTransportError(
                f"Seule une demande 'soumise' peut etre tariffée (actuel : {d.statut}).")
        d.prix_forfait = prix
        d.mode_tarif = mode_tarif
        d.tarif_motif = motif
        d.tarif_par = getattr(user, "id", None)
        d.date_tarification = datetime.utcnow()
        d.statut = TRANSPORT_TARIFEE
        _journaliser(db, d, action="tarifee", user=user,
                     details={"prix_forfait": float(prix_forfait),
                              "mode_tarif": mode_tarif, "motif": motif})
        db.commit()
        db.refresh(d)
        return DemandeTransportService._to_dict(d)

    @staticmethod
    def confirmer(db: Session, demande_id: int, *, user: User) -> Dict[str, Any]:
        """Confirme la demande tariffée (accord client / planification)."""
        d = DemandeTransportService._get(db, demande_id)
        if d.statut != TRANSPORT_TARIFEE:
            raise DemandeTransportError(
                f"Seule une demande 'tarifee' peut etre confirmee (actuel : {d.statut}).")
        if d.prix_forfait is None:
            raise DemandeTransportError("Impossible de confirmer sans tarif.")
        d.statut = TRANSPORT_CONFIRMEE
        d.confirme_par = getattr(user, "id", None)
        d.date_confirmation = datetime.utcnow()
        _journaliser(db, d, action="confirmee", user=user)
        db.commit()
        db.refresh(d)
        return DemandeTransportService._to_dict(d)

    @staticmethod
    def refuser(
        db: Session, demande_id: int, *, user: User, motif: str,
    ) -> Dict[str, Any]:
        """Refuse la demande - motif obligatoire (traçabilité)."""
        d = DemandeTransportService._get(db, demande_id)
        if d.statut not in (TRANSPORT_SOUMISE, TRANSPORT_TARIFEE):
            raise DemandeTransportError(
                "Seule une demande soumise ou tariffée peut etre refusee.")
        if not motif or not motif.strip():
            raise DemandeTransportError("Le motif de refus est obligatoire.")
        d.statut = TRANSPORT_REFUSEE
        d.refuse_par = getattr(user, "id", None)
        d.date_refus = datetime.utcnow()
        d.motif_refus = motif.strip()
        _journaliser(db, d, action="refusee", user=user,
                     details={"motif": motif.strip()})
        db.commit()
        db.refresh(d)
        return DemandeTransportService._to_dict(d)

    @staticmethod
    def annuler(
        db: Session, demande_id: int, *, user: User, motif: Optional[str] = None,
    ) -> Dict[str, Any]:
        d = DemandeTransportService._get(db, demande_id)
        if d.statut == TRANSPORT_CONFIRMEE:
            raise DemandeTransportError(
                "Une demande confirmee ne peut pas etre annulee ici - passer par le transport.")
        if d.statut in (TRANSPORT_ANNULEE, TRANSPORT_REFUSEE):
            raise DemandeTransportError("Cette demande est deja cloturee.")
        d.statut = TRANSPORT_ANNULEE
        d.annule_par = getattr(user, "id", None)
        d.date_annulation = datetime.utcnow()
        d.motif_annulation = motif
        _journaliser(db, d, action="annulee", user=user,
                     details={"motif": motif})
        db.commit()
        db.refresh(d)
        return DemandeTransportService._to_dict(d)

    @staticmethod
    def lier_mission(
        db: Session, demande_id: int, *, user: User,
        mission_id: Optional[int] = None,
        camion_id: Optional[int] = None,
        conducteur_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Lie la demande confirmee a une mission de transport reelle.

        Deux modes :
        - ``mission_id`` fourni : rattache une mission existante (elle ne
          doit pas deja servir une autre demande de transport) ;
        - sinon : cree une mission PLANIFIEE depuis les champs de la
          demande (origine/destination, client, dates) - les champs non
          renseignes restent vides, jamais devines.

        Une seule mission par demande ; une demande deja liee est refusee.
        """
        d = DemandeTransportService._get(db, demande_id)
        if d.statut != TRANSPORT_CONFIRMEE:
            raise DemandeTransportError(
                "Seule une demande 'confirmee' peut etre planifiee en mission "
                f"(actuel : {d.statut}).")
        if d.mission_id:
            raise DemandeTransportError(
                f"Cette demande est deja liee a la mission #{d.mission_id}.")

        if mission_id is not None:
            m = db.query(Mission).filter(Mission.id == mission_id).first()
            if not m:
                raise DemandeTransportError(f"Mission {mission_id} introuvable.")
            deja = db.query(DemandeTransport).filter(
                DemandeTransport.mission_id == m.id,
                DemandeTransport.id != d.id).first()
            if deja:
                raise DemandeTransportError(
                    f"La mission #{m.id} est deja liee a {deja.reference}.")
        else:
            m = Mission(
                reference=_ref("MSN-CS"),
                client_id=d.client_id,
                type_mission="transport_client",
                statut=MissionStatus.PLANIFIEE,
                point_depart=d.origine,
                point_arrivee=d.destination or d.point_dechargement,
                date_debut_prevue=(
                    datetime.combine(d.date_debut, datetime.min.time())
                    if d.date_debut else None),
                camion_id=camion_id,
                conducteur_id=conducteur_id,
                company_id=getattr(d, "company_id", None),
                notes=(f"Issue de la demande de transport {d.reference}."
                       + (f" {d.notes}" if d.notes else "")),
            )
            db.add(m)
            db.flush()

        d.mission_id = m.id
        _journaliser(db, d, action="mission_liee", user=user,
                     details={"mission_id": m.id,
                              "mission_reference": getattr(m, "reference", None),
                              "cree": mission_id is None})
        db.commit()
        db.refresh(d)
        return DemandeTransportService._to_dict(d)

 # ------------------------------------------------------------------
 # Consultation
 # ------------------------------------------------------------------
    @staticmethod
    def _to_dict(d: DemandeTransport) -> Dict[str, Any]:
        return {
            "id": d.id,
            "reference": d.reference,
            "client_id": d.client_id,
            "client_nom": d.client.name if d.client else None,
            "article_id": d.article_id,
            "code_article": d.article.code if d.article else None,
            "designation_article": d.article.designation if d.article else None,
            "quantite": float(d.quantite) if d.quantite is not None else None,
            "unite": d.unite,
            "tonnage": float(d.tonnage) if d.tonnage is not None else None,
            "nb_camions": d.nb_camions,
            "type_camion": d.type_camion,
            "origine": d.origine,
            "destination": d.destination,
            "point_dechargement": d.point_dechargement,
            "date_debut": d.date_debut.isoformat() if d.date_debut else None,
            "date_fin": d.date_fin.isoformat() if d.date_fin else None,
            "mode_tarif": d.mode_tarif,
            "prix_forfait": float(d.prix_forfait) if d.prix_forfait is not None else None,
            "tarif_motif": d.tarif_motif,
            "canal": d.canal,
            "statut": d.statut,
            "date_demande": d.date_demande.isoformat() if d.date_demande else None,
            "date_tarification": d.date_tarification.isoformat() if d.date_tarification else None,
            "date_confirmation": d.date_confirmation.isoformat() if d.date_confirmation else None,
            "motif_refus": d.motif_refus,
            "motif_annulation": d.motif_annulation,
            "notes": d.notes,
            "tarifable": d.statut == TRANSPORT_SOUMISE,
            "confirmable": d.statut == TRANSPORT_TARIFEE,
            "planifiable": d.statut == TRANSPORT_CONFIRMEE and not d.mission_id,
            "mission_id": d.mission_id,
            "mission_reference": d.mission.reference if d.mission else None,
            "assigne_a": d.assigne_a,
            "assigne_nom": (d.assigne.full_name or d.assigne.username) if d.assigne else None,
        }

    @staticmethod
    def assigner(
        db: Session, demande_id: int, *, assigne_a: Optional[int],
        user: User,
    ) -> Dict[str, Any]:
        """Assigne (ou desassigne avec None) le dossier a un agent CS."""
        d = DemandeTransportService._get(db, demande_id)
        if assigne_a is not None:
            cible = db.query(User).filter(User.id == assigne_a).first()
            if not cible:
                raise DemandeTransportError(f"Utilisateur {assigne_a} introuvable.")
            if (getattr(d, "company_id", None) and getattr(cible, "company_id", None)
                    and cible.company_id != d.company_id):
                raise DemandeTransportError("L'agent assigne doit appartenir a la meme entreprise.")
        ancien = d.assigne_a
        d.assigne_a = assigne_a
        _journaliser(db, d, action="assignee", user=user,
                     details={"de": ancien, "vers": assigne_a})
        db.commit()
        db.refresh(d)
        return DemandeTransportService._to_dict(d)

    @staticmethod
    def lister(
        db: Session,
        *,
        client_id: Optional[int] = None,
        statut: Optional[str] = None,
        canal: Optional[str] = None,
        date_debut: Optional[date] = None,
        date_fin: Optional[date] = None,
    ) -> List[Dict[str, Any]]:
        q = db.query(DemandeTransport)
        if client_id is not None:
            q = q.filter(DemandeTransport.client_id == client_id)
        if statut:
            q = q.filter(DemandeTransport.statut == statut)
        if canal:
            q = q.filter(DemandeTransport.canal == canal)
        if date_debut:
            q = q.filter(DemandeTransport.date_demande >= datetime.combine(date_debut, datetime.min.time()))
        if date_fin:
            q = q.filter(DemandeTransport.date_demande <= datetime.combine(date_fin, datetime.max.time()))
        rows = q.order_by(DemandeTransport.created_at.desc()).all()
        return [DemandeTransportService._to_dict(d) for d in rows]

    @staticmethod
    def detail(db: Session, demande_id: int) -> Optional[Dict[str, Any]]:
        try:
            return DemandeTransportService._to_dict(DemandeTransportService._get(db, demande_id))
        except DemandeTransportError:
            return None


class NantissementError(Exception):
    """Erreur metier nantissement (renvoyee en 400 par le routeur)."""


class NantissementService:
    """Tierce detention : nantissements de stock finances par un tiers
    (ex. BGF). La quantite portee est gelee dans le silo tant que le
    financement n'est pas leve - elle ne sort pas au profit du client."""

    @staticmethod
    def creer(
        db: Session,
        *,
        client_id: int,
        code_article: str,
        quantite_nantie: float,
        article_id: Optional[int] = None,
        designation: Optional[str] = None,
        entrepot_id: Optional[int] = None,
        unite: str = "sacs",
        financier: Optional[str] = None,
        reference_financement: Optional[str] = None,
        montant_financement: Optional[float] = None,
        motif: Optional[str] = None,
        notes: Optional[str] = None,
        user: Optional[User] = None,
    ) -> Nantissement:
        if not client_id or not code_article:
            raise NantissementError("client_id et code_article sont requis.")
        if quantite_nantie is None or float(quantite_nantie) <= 0:
            raise NantissementError("La quantite nantie doit etre positive.")
        client = db.query(Client).filter(Client.id == client_id).first()
        if not client:
            raise NantissementError(f"Client {client_id} introuvable.")
        if article_id is None:
            article = db.query(Article).filter(Article.code == code_article).first()
            if article is not None:
                article_id = article.id
                designation = designation or article.designation
        n = Nantissement(
            reference=_ref("NAN"),
            client_id=client_id,
            article_id=article_id,
            code_article=code_article[:50],
            designation=(designation or "")[:200] or None,
            entrepot_id=entrepot_id,
            quantite_nantie=float(quantite_nantie),
            unite=(unite or "sacs")[:20],
            financier=(financier or "")[:200] or None,
            reference_financement=(reference_financement or "")[:100] or None,
            montant_financement=float(montant_financement) if montant_financement is not None else None,
            motif=motif,
            notes=notes,
            statut=NANTISSEMENT_ACTIF,
            cree_par=getattr(user, "id", None),
        )
        db.add(n)
        db.flush()
        _journaliser(db, n, action="cree", user=user,
                     details={"client_id": client_id, "code_article": code_article,
                              "quantite_nantie": float(quantite_nantie),
                              "financier": financier})
        db.commit()
        db.refresh(n)
        NantissementService._notifier(db, n, client)
        NantissementService._alerte_externe(
            db, n, client, evenement="creation")
        return n

    @staticmethod
    def _alerte_externe(
        db: Session, n: Nantissement, client: Client, *, evenement: str,
    ) -> int:
        """Alerte SMS/WhatsApp via ESCALATION_ALERT_WEBHOOK_URL : les
        gestionnaires de stock et la direction financiere sont joints
        sur leurs telephones reels. Best-effort : l'evenement metier est
        deja commite, l'absence de webhook ou de telephone ne bloque rien
        et n'est jamais presente comme un envoi reussi."""
        import logging
        from sqlalchemy import text as _text
        from app.services import escalation_service

        try:
            company_id = getattr(n, "company_id", None) or getattr(client, "company_id", None)
            if not company_id:
                return 0
            user_ids = set(_ids_users_par_roles(
                db, company_id, ("CHEF_MAGASIN", "DIRECTEUR_FINANCIER")))
            if not user_ids:
                return 0
            rows = db.execute(_text(
                "SELECT id, phone FROM users WHERE company_id = :cid "
                "AND is_active = 1 AND phone IS NOT NULL AND phone != ''"),
                {"cid": company_id}).fetchall()
            phones = {r[0]: r[1] for r in rows}
            recipients = [{"user_id": uid, "phone": phones[uid]}
                          for uid in user_ids if uid in phones]
            if not recipients:
                return 0
            client_nom = getattr(client, "name", None) or f"client {client.id}"
            escalation_service.queue_external_alert({
                "escalation_id": None,
                "company_id": company_id,
                "domaine": "nantissement",
                "niveau": 2,
                "role_cible": "CHEF_MAGASIN",
                "motif": (
                    f"Nantissement {n.reference} ({evenement}) - {client_nom} : "
                    f"{float(n.quantite_nantie or 0):g} {n.unite or ''} de "
                    f"{n.code_article}"
                    + (f" - {n.financier}" if n.financier else "")
                    + (" - SILO BLOQUE" if evenement == "creation" else " - LEVEE")),
                "entite_type": "nantissement",
                "entite_id": n.id,
                "recipients": recipients,
            })
            return len(recipients)
        except Exception:
            logging.getLogger(__name__).warning(
                "Alerte externe nantissement impossible pour %s",
                getattr(n, "reference", n), exc_info=True)
            return 0

    @staticmethod
    def _notifier(db: Session, n: Nantissement, client: Client) -> int:
        """Notifie le magasin (blocage effectif) et la comptabilite
        (financement en cours). Best-effort."""
        import logging
        from app.models.notifications import Notification

        company_id = getattr(n, "company_id", None) or getattr(client, "company_id", None)
        if not company_id:
            return 0
        client_nom = getattr(client, "name", None) or f"client {client.id}"
        corps = (f"{n.reference} - {client_nom} : {float(n.quantite_nantie):g} "
                 f"{n.unite or ''} de {n.code_article} nantis"
                 + (f" ({n.financier})" if n.financier else "") + ".")
        nb = 0
        now = datetime.utcnow()
        try:
            for departement, titre, roles in (
                ("magasin", "Nantissement actif - stock gele",
                 ("CHEF_MAGASIN", "MAGASINIER")),
                ("comptabilite", "Financement nantissement en cours",
                 ("CHEF_COMPTABLE", "COMPTABLE")),
            ):
                for uid in set(_ids_users_par_roles(db, company_id, roles)):
                    db.add(Notification(
                        numero_notification=f"NT-{n.id}-{uid}-{departement}",
                        destinataire_id=uid, type_canal="in_app",
                        categorie="customer_service",
                        titre=f"{titre} - {n.reference}"[:200],
                        corps=f"{corps} Bloque jusqu'a levee du nantissement."[:2000],
                        donnees={"nantissement_id": n.id, "reference": n.reference,
                                 "departement": departement},
                        priorite="haute", statut="envoye",
                        date_envoi=now, company_id=company_id))
                    nb += 1
            db.commit()
        except Exception:
            db.rollback()
            logging.getLogger(__name__).warning(
                "Notification nantissement impossible pour %s", n.reference,
                exc_info=True)
            return 0
        return nb

    @staticmethod
    def lever(
        db: Session, nantissement_id: int, *, user: User,
        motif: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Leve le nantissement : la marchandise redevient retirable."""
        n = NantissementService._get(db, nantissement_id)
        if n.statut != NANTISSEMENT_ACTIF:
            raise NantissementError("Ce nantissement est deja leve.")
        n.statut = NANTISSEMENT_LEVE
        n.leve_par = getattr(user, "id", None)
        n.date_levee = datetime.utcnow()
        n.motif_levee = motif
        _journaliser(db, n, action="leve", user=user,
                     details={"motif": motif})
        db.commit()
        db.refresh(n)
        NantissementService._alerte_externe(
            db, n, n.client, evenement="levee")
        return NantissementService._to_dict(n)

    @staticmethod
    def _get(db: Session, nantissement_id: int) -> Nantissement:
        n = db.query(Nantissement).filter(Nantissement.id == nantissement_id).first()
        if not n:
            raise NantissementError(f"Nantissement {nantissement_id} introuvable.")
        return n

    @staticmethod
    def quantite_nantie_active(
        db: Session, *, code_article: str, entrepot_id: Optional[int],
        company_id: Optional[int] = None,
    ) -> float:
        """Somme des quantites nantiees actives pour (article, entrepot)."""
        q = db.query(Nantissement).filter(
            Nantissement.code_article == code_article,
            Nantissement.statut == NANTISSEMENT_ACTIF)
        if entrepot_id is not None:
            q = q.filter(Nantissement.entrepot_id == entrepot_id)
        else:
            q = q.filter(Nantissement.entrepot_id.is_(None))
        if company_id:
            q = q.filter(Nantissement.company_id == company_id)
        return sum(float(n.quantite_nantie or 0) for n in q.all())

    @staticmethod
    def _to_dict(n: Nantissement) -> Dict[str, Any]:
        return {
            "id": n.id,
            "reference": n.reference,
            "client_id": n.client_id,
            "client_nom": n.client.name if n.client else None,
            "article_id": n.article_id,
            "code_article": n.code_article,
            "designation": n.designation,
            "entrepot_id": n.entrepot_id,
            "quantite_nantie": float(n.quantite_nantie or 0),
            "unite": n.unite,
            "financier": n.financier,
            "reference_financement": n.reference_financement,
            "montant_financement": float(n.montant_financement) if n.montant_financement is not None else None,
            "motif": n.motif,
            "statut": n.statut,
            "date_nantissement": n.date_nantissement.isoformat() if n.date_nantissement else None,
            "date_levee": n.date_levee.isoformat() if n.date_levee else None,
            "motif_levee": n.motif_levee,
            "notes": n.notes,
            "levant": n.statut == NANTISSEMENT_ACTIF,
        }

    @staticmethod
    def lister(
        db: Session,
        *,
        client_id: Optional[int] = None,
        code_article: Optional[str] = None,
        entrepot_id: Optional[int] = None,
        statut: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        q = db.query(Nantissement)
        if client_id is not None:
            q = q.filter(Nantissement.client_id == client_id)
        if code_article:
            q = q.filter(Nantissement.code_article.ilike(f"%{code_article}%"))
        if entrepot_id is not None:
            q = q.filter(Nantissement.entrepot_id == entrepot_id)
        if statut:
            q = q.filter(Nantissement.statut == statut)
        rows = q.order_by(Nantissement.created_at.desc()).all()
        return [NantissementService._to_dict(n) for n in rows]

    @staticmethod
    def detail(db: Session, nantissement_id: int) -> Optional[Dict[str, Any]]:
        try:
            return NantissementService._to_dict(NantissementService._get(db, nantissement_id))
        except NantissementError:
            return None


class ReclamationError(Exception):
    """Erreur metier reclamation (renvoyee en 400 par le routeur)."""


class ReclamationService:
    """Reclamations clients : avaries, manquants, retards, pertes.

    Workflow : ``declaree`` -> ``en_instruction`` (le CS instruit) ->
    ``resolue`` (resolution motivee + indemnite arrete reelle) ->
    ``cloturee`` ; ou ``refusee`` avec motif obligatoire. Le systeme
    n'invente ni degat ni indemnite : tout montant est saisi par un
    humain, tout refus est motive.
    """

    @staticmethod
    def creer(
        db: Session,
        *,
        client_id: int,
        type_reclamation: str,
        description: str,
        gravite: str = "normale",
        montant_reclame: Optional[float] = None,
        demande_retrait_id: Optional[int] = None,
        demande_transport_id: Optional[int] = None,
        canal: str = "customer_service",
        notes: Optional[str] = None,
        user: Optional[User] = None,
    ) -> Reclamation:
        if not client_id:
            raise ReclamationError("client_id est requis.")
        if type_reclamation not in RECL_TYPES:
            raise ReclamationError(
                f"Type de reclamation invalide : {type_reclamation}. "
                f"Types : {', '.join(RECL_TYPES)}")
        if gravite not in RECL_GRAVITES:
            raise ReclamationError(f"Gravite invalide : {gravite}.")
        if not description or not description.strip():
            raise ReclamationError("La description du litige est obligatoire.")
        client = db.query(Client).filter(Client.id == client_id).first()
        if not client:
            raise ReclamationError(f"Client {client_id} introuvable.")
        if demande_retrait_id is not None:
            demande_retrait = db.query(DemandeRetrait).filter(
                DemandeRetrait.id == demande_retrait_id).first()
            if not demande_retrait:
                raise ReclamationError(f"Demande de retrait {demande_retrait_id} introuvable.")
            if demande_retrait.client_id != client_id:
                raise ReclamationError(
                    "La demande de retrait liee doit appartenir au client de la reclamation.")
        if demande_transport_id is not None:
            demande_transport = db.query(DemandeTransport).filter(
                DemandeTransport.id == demande_transport_id).first()
            if not demande_transport:
                raise ReclamationError(f"Demande de transport {demande_transport_id} introuvable.")
            if demande_transport.client_id != client_id:
                raise ReclamationError(
                    "La demande de transport liee doit appartenir au client de la reclamation.")
        montant_reclame_value = None
        if montant_reclame is not None:
            try:
                montant_reclame_value = float(montant_reclame)
            except (TypeError, ValueError):
                montant_reclame_value = float("nan")
            if not math.isfinite(montant_reclame_value) or montant_reclame_value < 0:
                raise ReclamationError(
                    "Le montant reclame doit etre une valeur finie positive ou nulle.")

        r = Reclamation(
            reference=_ref("REC"),
            client_id=client_id,
            type_reclamation=type_reclamation,
            gravite=gravite,
            description=description.strip(),
            montant_reclame=montant_reclame_value,
            demande_retrait_id=demande_retrait_id,
            demande_transport_id=demande_transport_id,
            canal=canal or "customer_service",
            statut=RECL_DECLAREE,
            declare_par=getattr(user, "id", None),
            notes=notes,
        )
        db.add(r)
        db.flush()
        _journaliser(db, r, action="declaree", user=user,
                     details={"type": type_reclamation, "gravite": gravite,
                              "montant_reclame": montant_reclame})
        db.commit()
        db.refresh(r)
        ReclamationService._notifier(db, r, client)
        return r

    @staticmethod
    def _notifier(db: Session, r: Reclamation, client: Client) -> int:
        """Notifie le customer service et la direction (litige client)."""
        import logging
        from app.models.notifications import Notification

        company_id = getattr(r, "company_id", None) or getattr(client, "company_id", None)
        if not company_id:
            return 0
        client_nom = getattr(client, "name", None) or f"client {client.id}"
        corps = (f"{r.reference} - {client_nom} : {r.type_reclamation} "
                 f"({r.gravite}) - {r.description[:200]}")
        nb = 0
        now = datetime.utcnow()
        try:
            for roles in (("RESPONSABLE_COMMERCIAL",), ("CHEF_EXPLOITATION",)):
                for uid in set(_ids_users_par_roles(db, company_id, roles)):
                    db.add(Notification(
                        numero_notification=f"RC-{r.id}-{uid}",
                        destinataire_id=uid, type_canal="in_app",
                        categorie="customer_service",
                        titre=f"Reclamation client - {r.reference}"[:200],
                        corps=corps[:2000],
                        donnees={"reclamation_id": r.id, "reference": r.reference,
                                 "gravite": r.gravite, "type": r.type_reclamation},
                        priorite="haute" if r.gravite in ("haute", "critique") else "normale",
                        statut="envoye", date_envoi=now, company_id=company_id))
                    nb += 1
            db.commit()
        except Exception:
            db.rollback()
            logging.getLogger(__name__).warning(
                "Notification reclamation impossible pour %s", r.reference,
                exc_info=True)
            return 0
        return nb

    @staticmethod
    def _get(db: Session, reclamation_id: int) -> Reclamation:
        r = db.query(Reclamation).filter(Reclamation.id == reclamation_id).first()
        if not r:
            raise ReclamationError(f"Reclamation {reclamation_id} introuvable.")
        return r

    @staticmethod
    def instruire(db: Session, reclamation_id: int, *, user: User) -> Dict[str, Any]:
        r = ReclamationService._get(db, reclamation_id)
        if r.statut != RECL_DECLAREE:
            raise ReclamationError(
                f"Seule une reclamation 'declaree' peut etre instruite (actuel : {r.statut}).")
        r.statut = RECL_EN_INSTRUCTION
        r.instruit_par = getattr(user, "id", None)
        r.date_instruction = datetime.utcnow()
        _journaliser(db, r, action="en_instruction", user=user)
        db.commit()
        db.refresh(r)
        return ReclamationService._to_dict(r)

    @staticmethod
    def assigner(db: Session, reclamation_id: int, *, assigne_a: Optional[int],
                 user: User) -> Dict[str, Any]:
        r = ReclamationService._get(db, reclamation_id)
        if assigne_a is not None:
            cible = db.query(User).filter(User.id == assigne_a).first()
            if not cible:
                raise ReclamationError(f"Utilisateur {assigne_a} introuvable.")
            if (getattr(r, "company_id", None) and getattr(cible, "company_id", None)
                    and cible.company_id != r.company_id):
                raise ReclamationError("L'agent assigne doit appartenir a la meme entreprise.")
        ancien = r.assigne_a
        r.assigne_a = assigne_a
        _journaliser(db, r, action="assignee", user=user,
                     details={"de": ancien, "vers": assigne_a})
        db.commit()
        db.refresh(r)
        return ReclamationService._to_dict(r)

    @staticmethod
    def resoudre(
        db: Session, reclamation_id: int, *, user: User,
        resolution: str, montant_indemnite: Optional[float] = None,
    ) -> Dict[str, Any]:
        """Resolution motivee obligatoire ; l'indemnite est un montant
        REELlement arrete par le decideur (jamais calculee au hasard)."""
        if not resolution or not resolution.strip():
            raise ReclamationError("La resolution motivee est obligatoire.")
        montant_indemnite_value = None
        if montant_indemnite is not None:
            try:
                montant_indemnite_value = float(montant_indemnite)
            except (TypeError, ValueError):
                montant_indemnite_value = float("nan")
            if not math.isfinite(montant_indemnite_value) or montant_indemnite_value < 0:
                raise ReclamationError(
                    "L'indemnite doit etre une valeur finie positive ou nulle.")
        r = ReclamationService._get(db, reclamation_id)
        if r.statut not in (RECL_DECLAREE, RECL_EN_INSTRUCTION):
            raise ReclamationError(
                f"Cette reclamation ne peut plus etre resolue (statut : {r.statut}).")
        r.statut = RECL_RESOLUE
        r.resolu_par = getattr(user, "id", None)
        r.date_resolution = datetime.utcnow()
        r.resolution = resolution.strip()
        if montant_indemnite is not None:
            r.montant_indemnite = montant_indemnite_value
        _journaliser(db, r, action="resolue", user=user,
                     details={"resolution": resolution.strip(),
                              "montant_indemnite": montant_indemnite})
        db.commit()
        db.refresh(r)
        return ReclamationService._to_dict(r)

    @staticmethod
    def refuser(db: Session, reclamation_id: int, *, user: User, motif: str) -> Dict[str, Any]:
        if not motif or not motif.strip():
            raise ReclamationError("Le motif de refus est obligatoire.")
        r = ReclamationService._get(db, reclamation_id)
        if r.statut in (RECL_CLOTUREE, RECL_REFUSEE, RECL_RESOLUE):
            raise ReclamationError(f"Cette reclamation est deja cloturee ({r.statut}).")
        r.statut = RECL_REFUSEE
        r.refuse_par = getattr(user, "id", None)
        r.date_refus = datetime.utcnow()
        r.motif_refus = motif.strip()
        _journaliser(db, r, action="refusee", user=user,
                     details={"motif": motif.strip()})
        db.commit()
        db.refresh(r)
        return ReclamationService._to_dict(r)

    @staticmethod
    def cloturer(db: Session, reclamation_id: int, *, user: User) -> Dict[str, Any]:
        """Cloture apres resolution (ou refus) - trace la fin du dossier."""
        r = ReclamationService._get(db, reclamation_id)
        if r.statut not in (RECL_RESOLUE, RECL_REFUSEE):
            raise ReclamationError(
                "Seule une reclamation resolue ou refusee peut etre cloturee.")
        r.statut = RECL_CLOTUREE
        r.clos_par = getattr(user, "id", None)
        r.date_cloture = datetime.utcnow()
        _journaliser(db, r, action="cloturee", user=user)
        db.commit()
        db.refresh(r)
        return ReclamationService._to_dict(r)

    @staticmethod
    def _to_dict(r: Reclamation) -> Dict[str, Any]:
        return {
            "id": r.id,
            "reference": r.reference,
            "client_id": r.client_id,
            "client_nom": r.client.name if r.client else None,
            "type_reclamation": r.type_reclamation,
            "gravite": r.gravite,
            "description": r.description,
            "montant_reclame": float(r.montant_reclame) if r.montant_reclame is not None else None,
            "montant_indemnite": float(r.montant_indemnite) if r.montant_indemnite is not None else None,
            "demande_retrait_id": r.demande_retrait_id,
            "demande_transport_id": r.demande_transport_id,
            "canal": r.canal,
            "statut": r.statut,
            "date_declaration": r.date_declaration.isoformat() if r.date_declaration else None,
            "assigne_a": r.assigne_a,
            "assigne_nom": (r.assigne.full_name or r.assigne.username) if r.assigne else None,
            "date_instruction": r.date_instruction.isoformat() if r.date_instruction else None,
            "resolution": r.resolution,
            "date_resolution": r.date_resolution.isoformat() if r.date_resolution else None,
            "motif_refus": r.motif_refus,
            "date_refus": r.date_refus.isoformat() if r.date_refus else None,
            "notes": r.notes,
            "instruisible": r.statut == RECL_DECLAREE,
            "resolvable": r.statut in (RECL_DECLAREE, RECL_EN_INSTRUCTION),
            "cloturable": r.statut in (RECL_RESOLUE, RECL_REFUSEE),
        }

    @staticmethod
    def lister(
        db: Session,
        *,
        client_id: Optional[int] = None,
        statut: Optional[str] = None,
        gravite: Optional[str] = None,
        type_reclamation: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        q = db.query(Reclamation)
        if client_id is not None:
            q = q.filter(Reclamation.client_id == client_id)
        if statut:
            q = q.filter(Reclamation.statut == statut)
        if gravite:
            q = q.filter(Reclamation.gravite == gravite)
        if type_reclamation:
            q = q.filter(Reclamation.type_reclamation == type_reclamation)
        rows = q.order_by(Reclamation.created_at.desc()).all()
        return [ReclamationService._to_dict(r) for r in rows]

    @staticmethod
    def detail(db: Session, reclamation_id: int) -> Optional[Dict[str, Any]]:
        try:
            return ReclamationService._to_dict(ReclamationService._get(db, reclamation_id))
        except ReclamationError:
            return None


# ---------------------------------------------------------------------------
# Pilotage customer service : tableau de bord, rapport d'activite
# hierarchique et dossier client 360.
# ---------------------------------------------------------------------------
def _counts_par_statut(db: Session, model, statut_col) -> Dict[str, int]:
    from sqlalchemy import func
    return {
        (row[0] or "inconnu"): int(row[1])
        for row in db.query(statut_col, func.count(model.id))
        .group_by(statut_col).all()
    }


def tableau_de_bord(db: Session) -> Dict[str, Any]:
    """KPIs reels du customer service : volumes par statut, anciennete des
    dossiers non clotures, reclamations ouvertes. Aucun chiffre invente."""
    from sqlalchemy import func

    retraits = _counts_par_statut(db, DemandeRetrait, DemandeRetrait.statut)
    transports = _counts_par_statut(db, DemandeTransport, DemandeTransport.statut)
    nantissements = _counts_par_statut(db, Nantissement, Nantissement.statut)
    reclamations = _counts_par_statut(db, Reclamation, Reclamation.statut)

    now = datetime.utcnow()
    ouvert_retrait = db.query(func.min(DemandeRetrait.date_demande)).filter(
        DemandeRetrait.statut.in_([RETRAIT_BLOQUEE, RETRAIT_VALIDEE])).scalar()
    ouvert_transport = db.query(func.min(DemandeTransport.date_demande)).filter(
        DemandeTransport.statut.in_([TRANSPORT_SOUMISE, TRANSPORT_TARIFEE])).scalar()

    def _age_jours(dt):
        return (now - dt).days if dt else None

    nb_actions = db.query(func.count(CSAction.id)).scalar() or 0
    return {
        "demandes_retrait": retraits,
        "demandes_transport": transports,
        "nantissements": nantissements,
        "reclamations": reclamations,
        "evenements_journal": int(nb_actions),
        "dossier_le_plus_ancien_jours": {
            "retrait_bloque_ou_valide": _age_jours(ouvert_retrait),
            "transport_soumis_ou_tarife": _age_jours(ouvert_transport),
        },
    }


def rapport_activite(
    db: Session, user: User,
    *, date_debut: Optional[date] = None,
    date_fin: Optional[date] = None,
) -> Dict[str, Any]:
    """Production customer service par agent sur la periode.

    Perimetre = ``visible_user_ids`` : un chef (level 2) voit la production
    de ses subordonnes, un agent standard la sienne, un admin celle de
    l'entreprise - « les rapports remontent chez le chef », jamais plus
    large que la visibilite hierarchique existante.
    """
    from app.core.permissions import visible_user_ids

    debut_dt = datetime.combine(date_debut, datetime.min.time()) if date_debut else None
    fin_dt = datetime.combine(date_fin, datetime.max.time()) if date_fin else None

    q = db.query(CSAction)
    if debut_dt:
        q = q.filter(CSAction.created_at >= debut_dt)
    if fin_dt:
        q = q.filter(CSAction.created_at <= fin_dt)

    visibles = visible_user_ids(db, user)
    if visibles is not None:
        q = q.filter(CSAction.user_id.in_(list(visibles) or [-1]))
    if getattr(user, "company_id", None):
        q = q.filter(CSAction.company_id == user.company_id)

    actions = q.all()
    par_agent: Dict[int, Dict[str, Any]] = {}
    for a in actions:
        uid = a.user_id or 0
        entry = par_agent.setdefault(uid, {
            "user_id": uid or None,
            "user_nom": (a.user.full_name or a.user.username) if a.user else ("Inconnu" if uid == 0 else f"#{uid}"),
            "total": 0, "par_action": {}, "par_domaine": {},
        })
        entry["total"] += 1
        entry["par_action"][a.action] = entry["par_action"].get(a.action, 0) + 1
        entry["par_domaine"][a.entite_type] = entry["par_domaine"].get(a.entite_type, 0) + 1

    agents = sorted(par_agent.values(), key=lambda e: -e["total"])
    return {
        "periode": {
            "date_debut": date_debut.isoformat() if date_debut else None,
            "date_fin": date_fin.isoformat() if date_fin else None,
        },
        "nb_agents": len(agents),
        "total_actions": len(actions),
        "agents": agents,
    }


def dossier_client(db: Session, client_id: int) -> Dict[str, Any]:
    """Vue 360 du client : solvabilite reelle + historique de ses demandes
    (retraits, transport, reclamations) et nantissements."""
    client = db.query(Client).filter(Client.id == client_id).first()
    if not client:
        raise CustomerServiceError(f"Client {client_id} introuvable.")
    retraits = CustomerServiceService.lister(db, client_id=client_id)
    transports = DemandeTransportService.lister(db, client_id=client_id)
    reclamations = ReclamationService.lister(db, client_id=client_id)
    nantis = NantissementService.lister(db, client_id=client_id)
    return {
        "client_id": client_id,
        "client_nom": client.name if client else None,
        "solvabilite": CustomerServiceService.verifier_client_en_regle(db, client_id),
        "demandes_retrait": retraits,
        "demandes_transport": transports,
        "reclamations": reclamations,
        "nantissements": nantis,
        "compteurs": {
            "retraits": len(retraits),
            "transports": len(transports),
            "reclamations": len(reclamations),
            "reclamations_ouvertes": sum(
                1 for r in reclamations if r["statut"] in (RECL_DECLAREE, RECL_EN_INSTRUCTION)),
            "nantissements_actifs": sum(1 for n in nantis if n["statut"] == NANTISSEMENT_ACTIF),
        },
    }
