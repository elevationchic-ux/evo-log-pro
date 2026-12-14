"""Maintenance GMAO Avancée Service - Maintenance Préventive, Ordres de Travail, MTBF/MTTR/TCO"""
from datetime import datetime, date, timedelta, timezone
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session, joinedload


class MaintenancePreventiveService:
    """Planification automatique des ordres de travail préventifs par seuils km/heures"""

    SEUIL_KM = 10000
    INTERVALLE_MOIS = 3

    @staticmethod
    def generer_ordres_preventifs(db: Session, vehicule_ids: List[int]) -> Dict[str, Any]:
        """Cree reellement les OT preventifs en base quand les seuils sont atteints
        (10 000 km ou 3 mois depuis le dernier preventif). Aucun ordre invente :
        les vehicules encore sous seuil sont ignores et signales."""
        from app.models.parc import Maintenance, Vehicule

        now = datetime.now(timezone.utc)
        cres = []
        ignores = []
        for vid in vehicule_ids:
            veh = db.get(Vehicule, vid)
            if not veh or not veh.is_active:
                ignores.append({"vehicule_id": vid, "motif": "vehicule introuvable ou inactif"})
                continue
            dernier = (
                db.query(Maintenance)
                .options(joinedload(Maintenance.vehicule))
                .filter(
                    Maintenance.vehicule_id == vid,
                    Maintenance.type_maintenance.ilike("%prevent%"),)
                .order_by(Maintenance.id.desc())
                .first()
            )
            km_actuel = veh.kilometrage or 0
            km_depuis = (km_actuel - (dernier.kilometrage or 0)) if dernier else km_actuel
            mois_depuis = None
            if dernier and dernier.date_debut:
                ref = dernier.date_debut
                if ref.tzinfo is None:
                    ref = ref.replace(tzinfo=timezone.utc)
                mois_depuis = (now - ref).days / 30.44
            declencheur = None
            if dernier is None:
                declencheur = "aucun entretien preventif enregistre"
            elif km_depuis >= MaintenancePreventiveService.SEUIL_KM:
                declencheur = f"{km_depuis} km depuis le dernier preventif (seuil {MaintenancePreventiveService.SEUIL_KM})"
            elif mois_depuis is not None and mois_depuis >= MaintenancePreventiveService.INTERVALLE_MOIS:
                declencheur = f"{mois_depuis:.1f} mois depuis le dernier preventif (seuil {MaintenancePreventiveService.INTERVALLE_MOIS})"
            if not declencheur:
                ignores.append({
                    "vehicule_id": vid,
                    "immatriculation": veh.immatriculation,
                    "motif": "sous les seuils kilometeriques et calendaires",
                })
                continue
            ordre = Maintenance(
                vehicule_id=vid,
                type_maintenance="preventive",
                date_debut=now,
                kilometrage=km_actuel,
                description=f"Revision preventive generee automatiquement - {declencheur}",
                statut="planifie",
                created_at=now,)
            db.add(ordre)
            db.flush()
            cres.append({
                "ordre_id": f"OT-{ordre.id:05d}",
                "vehicule_id": vid,
                "immatriculation": veh.immatriculation,
                "type": "PREVENTIF",
                "statut": "PLANIFIE",
                "motif": declencheur,
                "date_planifiee": now.isoformat(),
            })
        db.commit()
        return {
            "ordres_generes": len(cres),
            "ordres": cres,
            "vehicules_ignores": ignores,
        }


class AnalyticsMaintenanceService:
    """KPIs de fiabilité MTBF/MTTR et TCO calculés depuis les ordres de
    maintenance réellement enregistrés (table ``maintenance``). Aucune valeur
    n'est inventée : sans données suffisantes, les métriques sont nulles et la
    réponse le signale."""

    @staticmethod
    def _maintenances_periode(db: Session, vehicule_id: int, periode_mois: int):
        from app.models.parc import Maintenance
        since = datetime.now(timezone.utc) - timedelta(days=int(periode_mois) * 30.44)
        return (
            db.query(Maintenance)
            .filter(Maintenance.vehicule_id == vehicule_id)
            .filter(Maintenance.date_debut >= since)
            .order_by(Maintenance.date_debut)
            .all()
        )

    @staticmethod
    def _est_corrective(m: Any) -> bool:
        t = (m.type_maintenance or "").lower()
        return "correct" in t or "panne" in t or "curatif" in t

    @staticmethod
    def calculer_mtbf_mttr(db: Session, vehicule_id: int, periode_mois: int = 12) -> Dict[str, Any]:
        from app.models.parc import Vehicule
        vehicule = db.get(Vehicule, vehicule_id)
        if vehicule is None:
            return {"vehicule_id": vehicule_id, "erreur": "Véhicule introuvable"}

        rows = AnalyticsMaintenanceService._maintenances_periode(db, vehicule_id, periode_mois)
        correctives = [m for m in rows if AnalyticsMaintenanceService._est_corrective(m)]

 # MTTR : durée moyenne des interventions correctives terminées (heures).
        durees_h = []
        for m in correctives:
            if m.date_debut and m.date_fin:
                d0 = m.date_debut if m.date_debut.tzinfo else m.date_debut.replace(tzinfo=timezone.utc)
                d1 = m.date_fin if m.date_fin.tzinfo else m.date_fin.replace(tzinfo=timezone.utc)
                durees_h.append(max((d1 - d0).total_seconds() / 3600.0, 0.0))
        mttr_h = round(sum(durees_h) / len(durees_h), 2) if durees_h else None

 # MTBF : moyenne calendaire (jours) entre deux pannes consécutives sur toute
 # l'historique du véhicule (pas seulement la fenêtre) - le découpage par
 # période fausserait la mesure.
        from app.models.parc import Maintenance
        historique = (
            db.query(Maintenance)
            .filter(Maintenance.vehicule_id == vehicule_id)
            .filter(Maintenance.date_debut.isnot(None))
            .order_by(Maintenance.date_debut)
            .all()
        )
        dates_pannes = []
        for m in historique:
            if AnalyticsMaintenanceService._est_corrective(m):
                d = m.date_debut
                dates_pannes.append(d if d.tzinfo else d.replace(tzinfo=timezone.utc))
        ecarts_jours = [
            (dates_pannes[i] - dates_pannes[i - 1]).total_seconds() / 86400.0
            for i in range(1, len(dates_pannes))
        ]
        mtbf_jours = round(sum(ecarts_jours) / len(ecarts_jours), 1) if ecarts_jours else None

 # Disponibilité : MTBF / (MTBF + MTTR) - approximation calendaire, pas un
 # compteur d'heures d'utilisation (aucune source d'heures moteur en base).
        dispo = None
        if mtbf_jours is not None and mttr_h is not None:
            mttr_j = mttr_h / 24.0
            dispo = round(100.0 * mtbf_jours / (mtbf_jours + mttr_j), 1) if (mtbf_jours + mttr_j) > 0 else None

        return {
            "vehicule_id": vehicule_id,
            "immatriculation": vehicule.immatriculation,
            "periode_analyse_mois": periode_mois,
            "pannes_enregistrees": len(correctives),
            "mtbf_jours": mtbf_jours,
            "mtbf_heures": round(mtbf_jours * 24, 1) if mtbf_jours is not None else None,
            "mttr_heures": mttr_h,
            "disponibilite_pct": dispo,
            "disponibilite_methode": "estimation calendaire MTBF/(MTBF+MTTR) - pas d'heures moteur en base",
            "devise": "XAF",
        }

    @staticmethod
    def calculer_tco_vehicule(db: Session, vehicule_id: int) -> Dict[str, Any]:
        """TCO partiel et honnête : seules les composantes réellement mesurables
        en base sont sommées (maintenance, amortissement linéaire sur valeur
        d'acquisition). Carburant, pneumatiques, assurance : absents -> null,
        jamais estimés."""
        from app.models.parc import Vehicule, Maintenance

        vehicule = db.get(Vehicule, vehicule_id)
        if vehicule is None:
            return {"vehicule_id": vehicule_id, "erreur": "Véhicule introuvable"}

        maintenances = (
            db.query(Maintenance)
            .filter(Maintenance.vehicule_id == vehicule_id)
            .all()
        )
        cout_maint = sum(float(m.cout or 0) for m in maintenances)
        cout_prev = sum(float(m.cout or 0) for m in maintenances
                        if "prev" in (m.type_maintenance or "").lower())
        cout_corr = cout_maint - cout_prev

        amortissement = None
        if vehicule.valeur_acquisition is not None:
            acquisition = float(vehicule.valeur_acquisition)
            actuelle = float(vehicule.valeur_actuelle) if vehicule.valeur_actuelle is not None else 0.0
            ref = vehicule.date_acquisition or vehicule.date_mise_service
            if ref:
                ref = ref if ref.tzinfo else ref.replace(tzinfo=timezone.utc)
                annees = max((datetime.now(timezone.utc) - ref).days / 365.25, 0.04)
                # Amortissement linéaire restant, ramené au mois.
                amortissement = round(max(acquisition - actuelle, 0.0) / annees / 12.0, 2)

 # Moyenne mensuelle de maintenance sur la période couverte par les OT.
        dates = sorted(m.date_debut for m in maintenances if m.date_debut)
        total_connu_mensuel = 0.0
        if dates and len(dates) > 1:
            d0 = dates[0] if dates[0].tzinfo else dates[0].replace(tzinfo=timezone.utc)
            d1 = dates[-1] if dates[-1].tzinfo else dates[-1].replace(tzinfo=timezone.utc)
            mois_couverts = max((d1 - d0).days / 30.44, 1.0)
            total_connu_mensuel = round(cout_maint / mois_couverts, 2)
        elif dates:
            total_connu_mensuel = round(cout_maint, 2)

        return {
            "vehicule_id": vehicule_id,
            "immatriculation": vehicule.immatriculation,
            "periode": "depuis la mise en service",
            "couts": {
                "maintenance_cumule_xaf": round(cout_maint, 2),
                "maintenance_preventive_xaf": round(cout_prev, 2),
                "maintenance_corrective_xaf": round(cout_corr, 2),
                "amortissement_mensuel_xaf": amortissement,
                "carburant": None,
                "pneumatiques": None,
                "assurance_et_taxes": None,
            },
            "total_connu_mensuel_xaf": total_connu_mensuel,
            "nb_ordres_maintenance": len(maintenances),
            "note": ("Composantes non mesurables en base (carburant, pneus, assurance, "
                     "taxes) renvoyées null : le TCO affiché est partiel, pas estimé."),
            "devise": "XAF",
        }


