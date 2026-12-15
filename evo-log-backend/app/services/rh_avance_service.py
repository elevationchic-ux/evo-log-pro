"""RH avancée service - Paie OHADA Cameroon, Recrutement, Formations

PAIE SANS PLACEHOLDER (2026-09 correction) : les salaires « 500 000 » et
primes « 50 000 » codés en dur et la masse salariale fictive de la
déclaration CNPS ont été retirés. Tous les calculs partent désormais des
fiches de paie réellement enregistrées (tables salaires / primes) ; sans
donnée saisie, le service refuse au lieu d'inventer. Le barème progressif
ci-dessous est la SEULE source d'IR du backend (rh_service y délègue).
"""
from datetime import datetime, date, timedelta
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from app.models.rh import (
    Conge, Absence, TempsTravail, Salaire, Prime,
    Formation, ParticipationFormation, OffreEmploi, Candidature,)
from app.models.user import User


def _bornes_periode(periode: str):
    """'YYYY-MM' -> (premier jour, dernier jour) du mois."""
    d = datetime.strptime(periode, "%Y-%m")
    debut = date(d.year, d.month, 1)
    if d.month == 12:
        fin = date(d.year, 12, 31)
    else:
        fin = date(d.year, d.month + 1, 1) - timedelta(days=1)
    return debut, fin


class PaieOHADAService:
    """Service de paie OHADA Cameroon"""

 # Taux CNPS Cameroun - sources officielles CNPS.cm / CLEISS (a
 # re-verifier a chaque loi de finances). Source unique pour tout le backend.
 #   - pension : 4,2 % cote salaries ET 4,2 % cote employeur, plafond
 #     750 000 FCFA/mois pour chacun ;
 #   - accidents du travail : charge PATRONALE uniquement (1,75 % risque
 #     faible, 2,5 % ou 5 % selon la classe - ici le taux plancher),
 #     assise sur la totalite du salaire (pas de plafond) ;
 #   - prestations familiales : 7 % patronal (regime general), meme
 #     plafond 750 000 FCFA/mois que la pension.
    TAUX_CNPS_PENSION = 0.042
    TAUX_CNPS_PATRONAL_PENSION = TAUX_CNPS_PENSION
    TAUX_CNPS_AT = 0.0175
    TAUX_CNPS_PRESTATIONS_FAMILIALES = 0.07
    PLAFOND_CNPS_MENSUEL = 750_000.0

    @staticmethod
    def _param_fiscal(db: Optional[Session], cle: str, defaut: Any) -> Any:
        """Paramètre fiscal effectif : surcharge tenant/global > défaut officiel."""
        if db is None:
            return defaut
        try:
            from app.services.parametre_fiscal_service import get as _pfget
            return _pfget(db, cle)
        except Exception:
            return defaut

    @staticmethod
    def _assiette_cnps(salaire_brut: float, db: Optional[Session] = None) -> float:
        """Assiette plafonnee CNPS (pension + prestations familiales)."""
        plafond = PaieOHADAService._param_fiscal(
            db, "plafond_cnps_mensuel", PaieOHADAService.PLAFOND_CNPS_MENSUEL)
        return min(float(salaire_brut or 0), float(plafond))

    @staticmethod
    def _brut_enregistre(db: Session, employe_id: int, periode: str) -> float:
        """Salaire brut réel d'un employé pour un mois, depuis la table salaires.

        Lève ValueError (et n'invente AUCUN chiffre) si aucune fiche n'est
        enregistrée pour la période.
        """
        debut, fin = _bornes_periode(periode)
        rec = db.query(Salaire).filter(
            Salaire.employe_id == employe_id,
            Salaire.periode_debut <= fin,
            Salaire.periode_fin >= debut,).first()
        if not rec:
            raise ValueError(
                f"Aucun salaire enregistré pour l'employé {employe_id} sur {periode}. "
                "Créez d'abord la fiche de paie  le bulletin ne peut pas être "
                "généré à partir d'un montant inventé."
            )
        heures_sup_montant = float(rec.heures_supplementaires or 0)
        if rec.taux_horaire_sup:
            heures_sup_montant = float(rec.heures_supplementaires or 0) * float(rec.taux_horaire_sup)
        primes = sum(
            float(getattr(rec, champ) or 0)
            for champ in (
                "prime_anciennete", "prime_performance", "prime_responsabilite",
                "prime_logement", "prime_transport", "prime_autre",)
        )
        return float(rec.salaire_base or 0) + heures_sup_montant + primes

    @staticmethod
    def bulletin_paie_complet(
        db: Session,
        employe_id: int,
        periode: str
    ) -> Dict[str, Any]:
        """Générer un bulletin de paie à partir de la fiche de paie enregistrée."""
        employe = db.query(User).filter(User.id == employe_id).first()
        if not employe:
            raise ValueError("Employé non trouvé")

 # Brut réel issu de la fiche de paie (plus de placeholder 500 000 / 50 000)
        salaire_brut = PaieOHADAService._brut_enregistre(db, employe_id, periode)

 # Primes du mois éventuellement portées par la table primes (statut approuvé)
        primes_approuvees = db.query(func.sum(Prime.montant)).filter(
            and_(Prime.employe_id == employe_id, Prime.periode == periode, Prime.statut == "approuve")
        ).scalar()
        montant_primes_table = float(primes_approuvees or 0)

        assiette_cnps = PaieOHADAService._assiette_cnps(salaire_brut, db)
        taux_pension = PaieOHADAService._param_fiscal(
            db, "cnps_pension_taux", PaieOHADAService.TAUX_CNPS_PENSION)
        cnps_retraites = assiette_cnps * float(taux_pension)
 # Les accidents du travail sont une charge PATRONALE : jamais retenus
 # sur le salaire du salarié (corrigé - l'ancien code précomptait 0,5 %).
        cnps_accidents = 0.0
        total_cnps = cnps_retraites

 # IRPP (Impôt sur le Revenu des Personnes Physiques - Cameroun ;
 # « IRGM » est le sigle gabonais, conservé comme alias historique).
        base_imposable = salaire_brut - total_cnps
        irgm = PaieOHADAService.calculer_irmg(base_imposable, db)

        net_a_payer = salaire_brut - total_cnps - irgm

        return {
            "employe_id": employe_id,
            "employe_nom": employe.full_name,
            "periode": periode,
            "salaire_brut": salaire_brut,
            "primes_table_apportees": montant_primes_table,
            "cnps_retraites": cnps_retraites,
            "cnps_accidents": cnps_accidents,
            "total_cnps": total_cnps,
            "base_imposable": base_imposable,
            "irmg": irgm,
            "net_a_payer": net_a_payer,
            "devise": "XAF",
            "source": "fiche de paie enregistrée (table salaires)"
        }
    
    @staticmethod
    def calculer_irpp(base_annuelle: float, db: Optional[Session] = None) -> float:
        """IRPP annuel - barème configurable (défaut : officiel MINFI/Cameroun).

        Revenu net global après abattement forfaitaire (défaut 500 000
        FCFA/an), puis barème progressif par tranches configurables
        (paramètres fiscaux ``irpp_abattement_annuel`` /
        ``irpp_tranches``) :
          0 - 2 000 000        : 10 %
          2 000 001 - 3 000 000: 15 %
          3 000 001 - 5 000 000: 25 %
          > 5 000 000          : 35 %
        """
        abattement = float(PaieOHADAService._param_fiscal(
            db, "irpp_abattement_annuel", 500_000.0))
        revenu = max(0.0, float(base_annuelle) - abattement)
        tranches = PaieOHADAService._param_fiscal(db, "irpp_tranches", None)
        if isinstance(tranches, list) and tranches:
            impôt = 0.0
            bas_tranche = 0.0
            for t in tranches:
                plafond = t.get("jusqua")
                taux = float(t.get("taux", 0))
                if plafond is None:
                    impôt += max(0.0, revenu - bas_tranche) * taux
                    break
                plafond = float(plafond)
                if revenu <= plafond:
                    impôt += max(0.0, revenu - bas_tranche) * taux
                    break
                impôt += (plafond - bas_tranche) * taux
                bas_tranche = plafond
            return impôt
        if revenu <= 2_000_000:
            return revenu * 0.10
        if revenu <= 3_000_000:
            return 200_000 + (revenu - 2_000_000) * 0.15
        if revenu <= 5_000_000:
            return 350_000 + (revenu - 3_000_000) * 0.25
        return 850_000 + (revenu - 5_000_000) * 0.35

    @staticmethod
    def calculer_irmg(base_imposable_mensuelle: float, db: Optional[Session] = None) -> float:
        """Retenue mensuelle IRPP sur base mensuelle.

        Applique le barème annuel officiel sur la base annualisée puis
        divise par 12 (équivalent au barème mensuel progressif)."""
        return PaieOHADAService.calculer_irpp(
            float(base_imposable_mensuelle) * 12, db) / 12
    
    @staticmethod
    def charges_sociales(
        db: Session,
        employe_id: int,
        periode: str
    ) -> Dict[str, Any]:
        """Charges PATRONALES CNPS depuis la fiche de paie enregistrée.

        Assiette officielle : pension patronale 4,2 % + prestations
        familiales 7 % sur le brut plafonné à 750 000 FCFA/mois ;
        accidents du travail 1,75 % (risque faible) sur la totalité du
        brut. Les taxes parafiscales formation ci-dessous sont des
        estimations documentées, à valider par un expert-comptable."""
        salaire_brut = PaieOHADAService._brut_enregistre(db, employe_id, periode)
        assiette = PaieOHADAService._assiette_cnps(salaire_brut, db)

        taux_pat_pension = float(PaieOHADAService._param_fiscal(
            db, "cnps_pension_taux", PaieOHADAService.TAUX_CNPS_PATRONAL_PENSION))
        taux_pf = float(PaieOHADAService._param_fiscal(
            db, "cnps_pf_taux", PaieOHADAService.TAUX_CNPS_PRESTATIONS_FAMILIALES))
        taux_at = float(PaieOHADAService._param_fiscal(
            db, "cnps_at_taux", PaieOHADAService.TAUX_CNPS_AT))
        cnps_patronal_pension = assiette * taux_pat_pension
        prestations_familiales = assiette * taux_pf
        cnps_accidents = salaire_brut * taux_at
        cnps_total = cnps_patronal_pension + prestations_familiales + cnps_accidents

 # Taxes parafiscales formation (taux configurables - estimations
 # documentées, à valider par un expert-comptable).
        taxe_apprentissage = salaire_brut * float(PaieOHADAService._param_fiscal(
            db, "taxe_apprentissage_taux", 0.0025))
        fonds_promotion = salaire_brut * float(PaieOHADAService._param_fiscal(
            db, "fonds_promotion_taux", 0.001))

        total_charges = cnps_total + taxe_apprentissage + fonds_promotion

        return {
            "employe_id": employe_id,
            "periode": periode,
            "salaire_brut": salaire_brut,
            "cnps_patronal_pension": cnps_patronal_pension,
            "prestations_familiales": prestations_familiales,
            "cnps_accidents": cnps_accidents,
            "cnps_total": cnps_total,
            "taxe_apprentissage": taxe_apprentissage,
            "fonds_promotion": fonds_promotion,
            "total_charges": total_charges,
            "devise": "XAF",
            "note": "Taxes parafiscales formation = taux indicatifs à valider ; CNPS selon barème officiel (plafond 750 000 FCFA/mois)."
        }
    
    @staticmethod
    def declaration_cnps(
        db: Session,
        periode: str
    ) -> Dict[str, Any]:
        """Déclaration CNPS mensuelle  assise sur les salaires RÉELLEMENT enregistrés.

        L'ancien code appliquait 500 000 FCFA fictifs à chaque utilisateur actif,
        produisant une masse salariale inventée pour un document opposable à
        l'employeur. Désormais : aucune fiche de paie enregistrée = erreur,
        pas de déclaration fantaisiste.
        """
        debut, fin = _bornes_periode(periode)
        fiches = db.query(Salaire).filter(
            Salaire.periode_debut <= fin,
            Salaire.periode_fin >= debut,).all()
        if not fiches:
            raise ValueError(
                f"Aucun salaire enregistré sur {periode} : la déclaration CNPS ne "
                "peut pas être produite (la masse salariale uniforme de 500 000 FCFA "
                "par défaut a été supprimée comme invention)."
            )

        total_salaires = 0.0
        cotis_salariales = 0.0
        cotis_patronales = 0.0
        for rec in fiches:
            brut = PaieOHADAService._brut_enregistre(db, rec.employe_id, periode)
            total_salaires += brut
            assiette = PaieOHADAService._assiette_cnps(brut, db)
            cotis_salariales += assiette * float(PaieOHADAService._param_fiscal(
                db, "cnps_pension_taux", PaieOHADAService.TAUX_CNPS_PENSION))
            cotis_patronales += (
                assiette * (float(PaieOHADAService._param_fiscal(
                    db, "cnps_pension_taux", PaieOHADAService.TAUX_CNPS_PATRONAL_PENSION))
                    + float(PaieOHADAService._param_fiscal(
                        db, "cnps_pf_taux", PaieOHADAService.TAUX_CNPS_PRESTATIONS_FAMILIALES)))
                + brut * float(PaieOHADAService._param_fiscal(
                    db, "cnps_at_taux", PaieOHADAService.TAUX_CNPS_AT))
            )

        return {
            "periode": periode,
            "nombre_employes_declares": len({rec.employe_id for rec in fiches}),
            "nombre_fiches_paie": len(fiches),
            "total_salaires": total_salaires,
            "cotisations_salariales": round(cotis_salariales, 2),
            "cotisations_patronales": round(cotis_patronales, 2),
            "total_cnps": round(cotis_salariales + cotis_patronales, 2),
            "date_declaration": date.today(),
            "statut": "a_deposer",
            "source": "table salaires (calcul réel, barème CNPS officiel)"
        }
    
    @staticmethod
    def dipe_declaration(
        db: Session,
        periode: str
    ) -> Dict[str, Any]:
        """DIPE - Déclaration Employeur, calculée depuis les fiches de paie réelles."""
        debut, fin = _bornes_periode(periode)
        fiches = db.query(Salaire).filter(
            Salaire.periode_debut <= fin,
            Salaire.periode_fin >= debut,).all()
        if not fiches:
            raise ValueError(
                f"Aucun salaire enregistré sur {periode} : la DIPE ne peut pas être "
                "pré-remplie avec des zéros comme si l'entreprise n'avait pas de salariés."
            )

        masse_salariale = 0.0
        charges = 0.0
        for rec in fiches:
            brut = PaieOHADAService._brut_enregistre(db, rec.employe_id, periode)
            masse_salariale += brut
            assiette = PaieOHADAService._assiette_cnps(brut, db)
            charges += (
                assiette * (float(PaieOHADAService._param_fiscal(
                    db, "cnps_pension_taux", PaieOHADAService.TAUX_CNPS_PATRONAL_PENSION))
                    + float(PaieOHADAService._param_fiscal(
                        db, "cnps_pf_taux", PaieOHADAService.TAUX_CNPS_PRESTATIONS_FAMILIALES)))
                + brut * float(PaieOHADAService._param_fiscal(
                    db, "cnps_at_taux", PaieOHADAService.TAUX_CNPS_AT))
            )

        return {
            "periode": periode,
            "nombre_employes": len({rec.employe_id for rec in fiches}),
            "masse_salariale": masse_salariale,
            "charges_sociales": round(charges, 2),
            "statut": "a_deposer",
            "source": "table salaires (calcul réel, barème CNPS officiel)"
        }


    @staticmethod
    def recapitulatif_annuel(db: Session, annee: int) -> List[Dict[str, Any]]:
        """Etat recapitulatif annuel de paie par employe.

        Cumule les fiches `salaires` de l'exercice : brut, net, CNPS
        salarial enregistre, et recalcule la part patronale CNPS
        (pension 4,2 % + prestations familiales 7 % plafonnées à
        750 000 FCFA/mois, AT 1,75 % sur la totalité) fiche par fiche.
        Aucun montant n'est estime : les cumuls viennent des fiches
        reellement enregistrees."""
        lignes = (
            db.query(Salaire)
            .filter(Salaire.annee == annee)
            .all()
        )
        par_employe: Dict[int, Dict[str, Any]] = {}
        for s in lignes:
            e = par_employe.setdefault(s.employe_id, {
                "employe_id": s.employe_id,
                "mois_payes": 0,
                "salaire_brut": 0.0,
                "salaire_net": 0.0,
                "cnps_salarial": 0.0,
                "irgm": 0.0,
            })
            brut = float(s.salaire_brut or 0)
            e["mois_payes"] += 1
            e["salaire_brut"] += brut
            e["salaire_net"] += float(s.salaire_net or 0)
            e["cnps_salarial"] += float(s.deductions_cnps or 0)
            e["irgm"] += float(s.deductions_impot or 0)
            assiette = PaieOHADAService._assiette_cnps(brut, db)
            e["cnps_patronal"] = e.get("cnps_patronal", 0.0) + (
                assiette * (float(PaieOHADAService._param_fiscal(
                    db, "cnps_pension_taux", PaieOHADAService.TAUX_CNPS_PATRONAL_PENSION))
                    + float(PaieOHADAService._param_fiscal(
                        db, "cnps_pf_taux", PaieOHADAService.TAUX_CNPS_PRESTATIONS_FAMILIALES)))
                + brut * float(PaieOHADAService._param_fiscal(
                    db, "cnps_at_taux", PaieOHADAService.TAUX_CNPS_AT))
            )

        resultats = []
        for e in par_employe.values():
            e["cnps_patronal"] = round(e.get("cnps_patronal", 0.0), 2)
            e["cout_total_employeur"] = round(e["salaire_brut"] + e["cnps_patronal"], 2)
            resultats.append(e)

        resultats.sort(key=lambda x: x["salaire_brut"], reverse=True)
        return resultats


class RecrutementService:
    """Service de recrutement - persistance REELLE (offres_emploi, candidatures).

    Aucun identifiant invente : l'objet creé est relis en base apres commit et
    le statut renvoie l'etat reellement stocke.
    """

    STATUTS_OFFRE = ("PUBLIEE", "CLOTUREE", "ANNULEE")
    STATUTS_CANDIDATURE = ("RECU", "PRESELECTIONNE", "ENTREVUE", "REFUSEE", "EMBAUCHE")

    @staticmethod
    def creer_offre_emploi(
        db: Session,
        titre: str,
        departement: str,
        description: str,
        type_contrat: str = "CDI",
        competences_requises: Optional[List[str]] = None,
        salaire_min: Optional[float] = None,
        salaire_max: Optional[float] = None,) -> OffreEmploi:
        """Creer et enregistrer une offre d'emploi."""
        import json as _json
        offre = OffreEmploi(
            titre=titre,
            departement=departement,
            type_contrat=type_contrat,
            description=description,
            competences_requises=_json.dumps(competences_requises or [], ensure_ascii=False),
            salaire_min=salaire_min,
            salaire_max=salaire_max,
            statut="PUBLIEE",)
        db.add(offre)
        db.commit()
        db.refresh(offre)
        return offre

    @staticmethod
    def enregistrer_candidature(
        db: Session,
        offre_id: int,
        candidat_nom: str,
        email: str,
        telephone: str,
        cv_url: Optional[str] = None,
        experience_annees: int = 0,) -> Candidature:
        """Enregistrer une candidature sur une offre existante (404 sinon)."""
        offre = db.query(OffreEmploi).filter(OffreEmploi.id == offre_id).first()
        if not offre:
            raise ValueError(f"Offre d'emploi {offre_id} introuvable")
        cand = Candidature(
            offre_id=offre.id,
            candidat_nom=candidat_nom,
            email=email,
            telephone=telephone,
            cv_url=cv_url,
            experience_annees=experience_annees or 0,
            statut="RECU",)
        db.add(cand)
        db.commit()
        db.refresh(cand)
        return cand

    @staticmethod
    def traiter_candidature(
        db: Session,
        candidature_id: int,
        decision: str,
        notes: Optional[str] = None
    ) -> Candidature:
        """Traiter une candidature : la decision modifie la ligne reellement en base."""
        decision = (decision or "").upper()
        if decision not in RecrutementService.STATUTS_CANDIDATURE:
            raise ValueError(
                "Decision invalide. Attendu : "
                + ", ".join(RecrutementService.STATUTS_CANDIDATURE)
            )
        cand = db.query(Candidature).filter(Candidature.id == candidature_id).first()
        if not cand:
            raise ValueError(f"Candidature {candidature_id} introuvable")
        cand.statut = decision
        cand.decision_notes = notes
        cand.date_decision = date.today()
        db.commit()
        db.refresh(cand)
        return cand


class FormationService:
    """Service de formation - persistance REELLE (formations, participations_formation)."""

    @staticmethod
    def plan_formation_annuel(
        db: Session,
        exercice_id: int
    ) -> Dict[str, Any]:
        """Bilan du plan de formation : agregation REELLE depuis la table formations.

        Sans sessions en base, les compteurs retournent 0 honnetes ; rien n'est
        invente.
        """
        from app.models.rh import Formation as _F

        sessions = db.query(_F).all()
        budget = sum(float(f.cout or 0) for f in sessions)
        nb_inscrits = db.query(func.count(ParticipationFormation.id)).scalar() or 0
        return {
            "exercice_id": exercice_id,
            "budget_formation": round(budget, 2),
            "nombre_formations": len(sessions),
            "nombre_inscrits": int(nb_inscrits),
            "statut": "en_cours" if sessions else "aucune_session",
            "source": "table formations (agregation reelle)",
        }

    @staticmethod
    def inscrire_formation(
        db: Session,
        employe_id: int,
        formation_id: int
    ) -> ParticipationFormation:
        """Inscrire un employe a une formation (identifiants reels, doublon 409)."""
        formation = db.query(Formation).filter(Formation.id == formation_id).first()
        if not formation:
            raise ValueError(f"Formation {formation_id} introuvable")
        employe = (
            db.query(User)
            .filter(User.id == employe_id, User.is_active.is_(True))
            .first()
        )
        if not employe:
            raise ValueError(f"Employe {employe_id} introuvable ou inactif")
        existant = (
            db.query(ParticipationFormation)
            .filter(
                ParticipationFormation.formation_id == formation_id,
                ParticipationFormation.employe_id == employe_id,)
            .first()
        )
        if existant:
            raise RuntimeError(
                f"Employe {employe_id} deja inscrit a la formation {formation_id}"
            )
        part = ParticipationFormation(formation_id=formation_id, employe_id=employe_id)
        db.add(part)
        db.commit()
        db.refresh(part)
        return part