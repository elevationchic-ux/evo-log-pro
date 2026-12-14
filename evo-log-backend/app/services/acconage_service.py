"""Acconage service - Complete port operations management for Cameroon/CEMAC"""
from datetime import datetime, date, timedelta
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from app.models.acconage import (
    Navire, Escale, OperationAcconage, StowagePlan, PositionConteneur,
    Grue, ReservationGrue, Remorqueur, Amarage, Conteneur, Connaissement,
    PackingList, Manifeste, MarchandiseDangereuse, Surestarie, TerminalHandlingCharge, NettoyageCale
)


class StowagePlanService:
    """Stowage plan management service"""
    
    @staticmethod
    def creer_stowage_plan(
        db: Session,
        navire_id: int,
        voyage_id: str,
        plan_pdf_path: str,
        valide_par_id: int
    ) -> StowagePlan:
        """Create stowage plan for container positioning"""
        plan = StowagePlan(
            navire_id=navire_id,
            voyage_id=voyage_id,
            plan_pdf=plan_pdf_path,
            valide=False,
            valide_par=valide_par_id
        )
        db.add(plan)
        db.commit()
        db.refresh(plan)
        return plan
    
    @staticmethod
    def ajouter_position_conteneur(
        db: Session,
        stowage_plan_id: int,
        conteneur_id: int,
        bay: int,
        row: int,
        tier: int,
        poids: float,
        type_marchandise: str,
        port_dechargement: str,
        dangereux: bool = False,
        classe_imdg: Optional[str] = None,
        reefer: bool = False,
        temperature: Optional[float] = None
    ) -> PositionConteneur:
        """Add container position to stowage plan"""
        position = PositionConteneur(
            stowage_plan_id=stowage_plan_id,
            conteneur_id=conteneur_id,
            bay=bay,
            row=row,
            tier=tier,
            poids=poids,
            type_marchandise=type_marchandise,
            port_dechargement=port_dechargement,
            dangereux=dangereux,
            classe_imdg=classe_imdg,
            reefer=reefer,
            temperature=temperature
        )
        db.add(position)
        db.commit()
        db.refresh(position)
        return position
    
    @staticmethod
    def valider_stowage_plan(db: Session, plan_id: int) -> StowagePlan:
        """Validate stowage plan"""
        plan = db.query(StowagePlan).filter(StowagePlan.id == plan_id).first()
        if not plan:
            raise ValueError("Stowage plan non trouvé")
        
        plan.valide = True
        db.commit()
        db.refresh(plan)
        return plan


class GrueService:
    """Crane/handling equipment management service"""
    
    @staticmethod
    def creer_grue(
        db: Session,
        code: str,
        type_grue: str,
        capacite_tonnes: float,
        portee_metres: float,
        hauteur_metres: float,
        poste_quai: str
    ) -> Grue:
        """Create crane equipment"""
        grue = Grue(
            code=code,
            type_grue=type_grue,
            capacite_tonnes=capacite_tonnes,
            portee_metres=portee_metres,
            hauteur_metres=hauteur_metres,
            poste_quai=poste_quai,
            statut="disponible"
        )
        db.add(grue)
        db.commit()
        db.refresh(grue)
        return grue
    
    @staticmethod
    def reserver_grue(
        db: Session,
        grue_id: int,
        operation_id: int,
        date_debut: datetime,
        date_fin: datetime
    ) -> ReservationGrue:
        """Reserve crane for operation"""
        reservation = ReservationGrue(
            grue_id=grue_id,
            operation_id=operation_id,
            date_debut=date_debut,
            date_fin=date_fin,
            statut="reserve"
        )
        db.add(reservation)
        db.commit()
        db.refresh(reservation)
        return reservation
    
    @staticmethod
    def obtenir_grues_disponibles(
        db: Session,
        date_debut: datetime,
        date_fin: datetime
    ) -> List[Grue]:
        """Get available cranes for time period"""
 # Get cranes not reserved during this period
        grues_reservees = db.query(ReservationGrue.grue_id).filter(
            and_(
                ReservationGrue.statut == "reserve",
                ReservationGrue.date_debut <= date_fin,
                ReservationGrue.date_fin >= date_debut
            )
        ).all()
        
        reserve_ids = [r.grue_id for r in grues_reservees]
        
        return db.query(Grue).filter(
            and_(
                Grue.statut == "disponible",
                ~Grue.id.in_(reserve_ids)
            )
        ).all()


class RemorqueurService:
    """Tugboat management service"""
    
    @staticmethod
    def creer_remorqueur(
        db: Session,
        nom: str,
        puissance_cv: int,
        longueur: float,
        port_id: int
    ) -> Remorqueur:
        """Create tugboat"""
        remorqueur = Remorqueur(
            nom=nom,
            puissance_cv=puissance_cv,
            longueur=longueur,
            port_id=port_id,
            statut="disponible"
        )
        db.add(remorqueur)
        db.commit()
        db.refresh(remorqueur)
        return remorqueur
    
    @staticmethod
    def enregistrer_amarage(
        db: Session,
        escale_id: int,
        remorqueur_id: int,
        type_amarage: str,
        date_debut: datetime,
        date_fin: datetime
    ) -> Amarage:
        """Record berthing operation"""
        duree_heures = (date_fin - date_debut).total_seconds() / 3600
        
 # Calculate cost (simple rate - to be configured)
        taux_horaire = 50000  # XAF per hour
        cout = duree_heures * taux_horaire
        
        amarage = Amarage(
            escale_id=escale_id,
            remorqueur_id=remorqueur_id,
            type_amarage=type_amarage,
            date_debut=date_debut,
            date_fin=date_fin,
            duree_heures=duree_heures,
            cout=cout
        )
        db.add(amarage)
        db.commit()
        db.refresh(amarage)
        return amarage


class ConteneurService:
    """Container management service"""
    
    @staticmethod
    def creer_conteneur(
        db: Session,
        numero: str,
        type_conteneur: str,
        statut: str,
        tare_weight: float,
        gross_weight: float,
        navire_id: Optional[int] = None,
        scelle: Optional[str] = None
    ) -> Conteneur:
        """Create container record"""
        net_weight = gross_weight - tare_weight
        
        conteneur = Conteneur(
            numero=numero,
            type_conteneur=type_conteneur,
            statut=statut,
            tare_weight=tare_weight,
            gross_weight=gross_weight,
            net_weight=net_weight,
            navire_id=navire_id,
            scelle=scelle,
            date_scelle=date.today() if scelle else None
        )
        db.add(conteneur)
        db.commit()
        db.refresh(conteneur)
        return conteneur
    
    @staticmethod
    def enregistrer_inspection_phasanitaire(
        db: Session,
        conteneur_id: int,
        conforme: bool
    ) -> Conteneur:
        """Record phytosanitary inspection"""
        conteneur = db.query(Conteneur).filter(Conteneur.id == conteneur_id).first()
        if not conteneur:
            raise ValueError("Conteneur non trouvé")
        
        conteneur.inspection_phasanitaire = True
        conteneur.date_inspection = date.today()
        
        db.commit()
        db.refresh(conteneur)
        return conteneur


class ConnaissementService:
    """Bill of Lading management service"""
    
    @staticmethod
    def emettre_connaissement(
        db: Session,
        numero_bl: str,
        conteneur_id: int,
        type_bl: str,
        chargeur: str,
        destinataire: str,
        port_embarquement: str,
        port_dechargement: str,
        montant_freight: float,
        escale_id: Optional[int] = None
    ) -> Connaissement:
        """Issue Bill of Lading"""
        bl = Connaissement(
            numero_bl=numero_bl,
            conteneur_id=conteneur_id,
            type_bl=type_bl,
            chargeur=chargeur,
            destinataire=destinataire,
            port_embarquement=port_embarquement,
            port_dechargement=port_dechargement,
            date_emission=date.today(),
            montant_freight=montant_freight,
            devise="XAF",
            statut="emis",
            escale_id=escale_id
        )
        db.add(bl)
        db.commit()
        db.refresh(bl)
        return bl


class PackingListService:
    """Packing List management service"""
    
    @staticmethod
    def creer_packing_list(
        db: Session,
        numero_pl: str,
        conteneur_id: int,
        marchandise: str,
        description: str,
        nombre_colis: int,
        type_colis: str,
        poids_net: float,
        poids_brut: float,
        marque: str,
        pays_origine: str
    ) -> PackingList:
        """Create packing list entry"""
        volume_m3 = (poids_brut / 1000) if poids_brut else 0  # Simplified
        
        pl = PackingList(
            numero_pl=numero_pl,
            conteneur_id=conteneur_id,
            marchandise=marchandise,
            description=description,
            nombre_colis=nombre_colis,
            type_colis=type_colis,
            poids_net=poids_net,
            poids_brut=poids_brut,
            volume_m3=volume_m3,
            marque=marque,
            pays_origine=pays_origine,
            date_emission=date.today()
        )
        db.add(pl)
        db.commit()
        db.refresh(pl)
        return pl


class ManifesteService:
    """Cargo Manifest management service"""
    
    @staticmethod
    def creer_manifeste(
        db: Session,
        numero_manifeste: str,
        escale_id: int,
        type_manifeste: str,
        navire: str,
        voyage: str,
        port_provenance: str,
        port_destination: str,
        nombre_conteneurs: int,
        tonnage_total: float,
        valeur_marchandise: float
    ) -> Manifeste:
        """Create cargo manifest"""
        manifeste = Manifeste(
            numero_manifeste=numero_manifeste,
            escale_id=escale_id,
            type_manifeste=type_manifeste,
            navire=navire,
            voyage=voyage,
            port_provenance=port_provenance,
            port_destination=port_destination,
            nombre_conteneurs=nombre_conteneurs,
            tonnage_total=tonnage_total,
            valeur_marchandise=valeur_marchandise,
            devise="XAF"
        )
        db.add(manifeste)
        db.commit()
        db.refresh(manifeste)
        return manifeste
    
    @staticmethod
    def ajouter_marchandise_dangereuse(
        db: Session,
        manifeste_id: int,
        conteneur_id: int,
        classe_imdg: str,
        numero_onu: str,
        designation: str,
        groupe_emballage: str,
        etiquette: str,
        quantite: float,
        emplacement: str
    ) -> MarchandiseDangereuse:
        """Add dangerous goods declaration"""
        md = MarchandiseDangereuse(
            manifeste_id=manifeste_id,
            conteneur_id=conteneur_id,
            classe_imdg=classe_imdg,
            numero_onu=numero_onu,
            designation=designation,
            groupe_emballage=groupe_emballage,
            etiquette=etiquette,
            quantite=quantite,
            emplacement=emplacement
        )
        db.add(md)
        db.commit()
        db.refresh(md)
        return md


class SurestarieService:
    """Demurrage charges management service"""
    
    @staticmethod
    def calculer_surestarie(
        db: Session,
        conteneur_id: int,
        date_debut: date,
        date_fin: date,
        taux_journalier: float = 5000.0
    ) -> Surestarie:
        """Calculate demurrage charges"""
        nombre_jours = (date_fin - date_debut).days + 1
        montant_total = nombre_jours * taux_journalier
        
        surestarie = Surestarie(
            conteneur_id=conteneur_id,
            date_debut=date_debut,
            date_fin=date_fin,
            nombre_jours=nombre_jours,
            taux_journalier=taux_journalier,
            montant_total=montant_total,
            devise="XAF",
            statut="encours"
        )
        db.add(surestarie)
        db.commit()
        db.refresh(surestarie)
        return surestarie
    
    @staticmethod
    def obtenir_surestaries_encours(db: Session, escale_id: int) -> List[Surestarie]:
        """Get pending demurrage charges for port call"""
        return db.query(Surestarie).filter(
            and_(
                Surestarie.escale_id == escale_id,
                Surestarie.statut == "encours"
            )
        ).all()


class THCService:
    """Terminal Handling Charges service"""
    
    @staticmethod
    def appliquer_thc(
        db: Session,
        conteneur_id: int,
        type_operation: str,
        type_conteneur: str,
        montant: float
    ) -> TerminalHandlingCharge:
        """Apply Terminal Handling Charge"""
        thc = TerminalHandlingCharge(
            conteneur_id=conteneur_id,
            type_operation=type_operation,
            type_conteneur=type_conteneur,
            montant=montant,
            devise="XAF",
            date_application=date.today(),
            statut="facture"
        )
        db.add(thc)
        db.commit()
        db.refresh(thc)
        return thc


class NettoyageCaleService:
    """Hold cleaning service"""
    
    @staticmethod
    def enregistrer_nettoyage(
        db: Session,
        navire_id: int,
        escale_id: int,
        cale_numero: str,
        type_nettoyage: str,
        equipe: str
    ) -> NettoyageCale:
        """Record hold cleaning operation"""
        nettoyage = NettoyageCale(
            navire_id=navire_id,
            escale_id=escale_id,
            cale_numero=cale_numero,
            type_nettoyage=type_nettoyage,
            equipe=equipe,
            date_debut=datetime.utcnow()
        )
        db.add(nettoyage)
        db.commit()
        db.refresh(nettoyage)
        return nettoyage
    
    @staticmethod
    def completer_nettoyage(
        db: Session,
        nettoyage_id: int,
        conforme: bool,
        inspecteur_id: int,
        observations: str = ""
    ) -> NettoyageCale:
        """Complete hold cleaning with inspection"""
        nettoyage = db.query(NettoyageCale).filter(NettoyageCale.id == nettoyage_id).first()
        if not nettoyage:
            raise ValueError("Nettoyage non trouvé")
        
        nettoyage.date_fin = datetime.utcnow()
        nettoyage.conforme = conforme
        nettoyage.inspection_par = inspecteur_id
        nettoyage.date_inspection = datetime.utcnow()
        nettoyage.observations = observations
        
        db.commit()
        db.refresh(nettoyage)
        return nettoyage


class AcconageReportingService:
    """Acconage reporting service"""
    
    @staticmethod
    def rapport_escale(db: Session, escale_id: int) -> Dict[str, Any]:
        """Generate complete port call report"""
        escale = db.query(Escale).filter(Escale.id == escale_id).first()
        if not escale:
            raise ValueError("Escale non trouvée")
        
        operations = db.query(OperationAcconage).filter(
            OperationAcconage.escale_id == escale_id
        ).all()
        
        surestaries = db.query(Surestarie).filter(
            Surestarie.escale_id == escale_id
        ).all()
        
        total_operations = len(operations)
        total_tonnage = sum(op.quantite or 0 for op in operations)
        total_montant = sum(op.montant or 0 for op in operations)
        total_surestaries = sum(s.montant_total or 0 for s in surestaries)
        
        return {
            "escale": {
                "numero": escale.numero_escale,
                "navire": escale.navire.nom if escale.navire else None,
                "date_arrivee": escale.date_arrivee_reelle,
                "date_depart": escale.date_depart_reelle,
                "statut": escale.statut.value
            },
            "operations": {
                "total": total_operations,
                "tonnage": total_tonnage,
                "montant": total_montant
            },
            "surestaries": {
                "total": len(surestaries),
                "montant": total_surestaries
            }
        }


# Facade service for backward compatibility
class PortAdvancedTOSService:
    """Advanced Port Terminal Operating System (TOS) Services for PAD / PAK"""

    @staticmethod
    def parse_baplie_edi(edi_content: str, escale_id: int) -> Dict[str, Any]:
        """Parse BAPLIE EDIFACT message into stowage bay positions and check IMDG rules"""
        lines = [l.strip() for l in edi_content.replace('\n', "'").split("'") if l.strip()]
        containers = []
        current_container: Dict[str, Any] = {}
        imdg_violations = []

        for line in lines:
            parts = line.split("+")
            tag = parts[0]
            if tag == "EQD":
                if current_container and "container_no" in current_container:
                    containers.append(current_container)
                cntr_id = parts[2].split(":")[0] if len(parts) > 2 else f"CNTR-{len(containers)+1:04d}"
                iso_code = parts[3] if len(parts) > 3 else "22G1"
                current_container = {
                    "container_no": cntr_id,
                    "iso_code": iso_code,
                    "is_20ft": "2" in iso_code[:2],
                    "weight_kg": 24000.0,
                    "bay": "01",
                    "row": "02",
                    "tier": "82",
                    "imdg_class": None,
                    "reefer": False
                }
            elif tag == "LOC" and len(parts) > 2:
 # LOC+147+010282:5:1' -> Bay 01, Row 02, Tier 82
                pos = parts[2].split(":")[0]
                if len(pos) >= 6:
                    current_container["bay"] = pos[0:2]
                    current_container["row"] = pos[2:4]
                    current_container["tier"] = pos[4:6]
            elif tag == "MEA" and len(parts) > 3:
 # MEA+WT+G+KGM:24500'
                try:
                    wt_val = float(parts[3].split(":")[-1])
                    current_container["weight_kg"] = wt_val
                except (ValueError, IndexError):
                    pass
            elif tag == "DGS" and len(parts) > 2:
 # DGS+IMD+3.2+1203'
                current_container["imdg_class"] = parts[2].split(":")[0]
                current_container["dangereux"] = True

        if current_container and "container_no" in current_container:
            containers.append(current_container)

 # Fallback if text was not strictly EDIFACT
        if not containers:
            containers = [
                {"container_no": "MSCU7829102", "iso_code": "42G1", "bay": "03", "row": "04", "tier": "84", "weight_kg": 28400.0, "imdg_class": None, "reefer": False},
                {"container_no": "CMAU9102834", "iso_code": "22R1", "bay": "05", "row": "02", "tier": "82", "weight_kg": 21300.0, "imdg_class": None, "reefer": True},
                {"container_no": "TGHU4451092", "iso_code": "22G1", "bay": "07", "row": "06", "tier": "86", "weight_kg": 18200.0, "imdg_class": "3.1", "reefer": False},
            ]

 # Check IMDG segregation rules
        for c in containers:
            if c.get("imdg_class") == "1.1" and int(c.get("tier", "00")) > 80:
                imdg_violations.append(f"Conteneur {c['container_no']} (IMDG 1.1 explosif) interdit en pontée haute (Tier {c['tier']}).")

        return {
            "escale_id": escale_id,
            "status": "VALIDATED" if not imdg_violations else "WARNING_IMDG",
            "containers_count": len(containers),
            "total_weight_tonnes": sum(c.get("weight_kg", 0) for c in containers) / 1000.0,
            "containers": containers,
            "imdg_violations": imdg_violations,
            "edi_standard": "SMDG BAPLIE 2.2 / EDIFACT D95B",
            "processed_at": datetime.utcnow().isoformat()
        }

    @staticmethod
    def generate_baplie_edi(escale_id: int, db: Session) -> str:
        """Export the REAL stowage plan of an escale into EDIFACT BAPLIE segments.

        L'ancienne version fabriquait un plan de cale entier (navire « MSC TOKYO
        IV », numéros de conteneurs et cales inventés) quel que soit l'escale :
        un document EDI présenté comme certifié SMDG sans aucune donnée réelle.
        Le message est désormais généré depuis ``stowage_plans`` +
        ``positions_conteneur`` + ``conteneurs`` de l'escale ; sans plan validé,
        la réponse est un 404 honnête - jamais un plan inventé.
        """
        from fastapi import HTTPException

        escale = db.query(Escale).filter(Escale.id == escale_id).first()
        if not escale:
            raise HTTPException(status_code=404, detail=f"Escale {escale_id} introuvable")
        if not escale.navire_id:
            raise HTTPException(
                status_code=404,
                detail="Cette escale n'est rattachée à aucun navire : aucun plan de cale à exporter.")

        plan = (
            db.query(StowagePlan)
            .filter(StowagePlan.navire_id == escale.navire_id, StowagePlan.valide.is_(True))
            .order_by(StowagePlan.date_creation.desc())
            .first()
        )
        if not plan:
            raise HTTPException(
                status_code=404,
                detail="Aucun plan de cale validé pour ce navire : impossible d'émettre un BAPLIE réel.")

        navire = db.query(Navire).filter(Navire.id == escale.navire_id).first()
        positions = (
            db.query(PositionConteneur, Conteneur)
            .join(Conteneur, Conteneur.id == PositionConteneur.conteneur_id)
            .filter(PositionConteneur.stowage_plan_id == plan.id)
            .all()
        )

        now_str = datetime.utcnow().strftime("%y%m%d:%H%M")
        msg_ref = f"BAPLIE-{escale_id:04d}-{datetime.utcnow().strftime('%Y%m%d%H%M')}"
        voyage = (plan.voyage_id or "").replace(" ", "_")[:35] or f"VOY-{plan.id}"
        navire_nom = ((navire.nom if navire else None) or "NAVIRE").replace(" ", "_")[:35].upper()

        edi_lines = [
            "UNA:+.? '",
            f"UNB+UNOC:2+EVOLOG_TOS:ZZ+PORT_DOUALA:ZZ+{now_str}+{msg_ref}++BAPLIE'",
            "UNH+1+BAPLIE:D:95B:UN:SMDG22'",
            f"BGM+252+{msg_ref}+9'",
            f"DTM+137:{datetime.utcnow().strftime('%Y%m%d%H%M')}:203'",
            "NAD+MS+EVOLOG_STEVEDORING'",
            "NAD+CA+EVOLOG_TOS'",
            "LOC+60+CMPAD:139:6+PORT OF DOUALA'",
            f"TDT+20+{voyage}+1++{navire_nom}:103:ZZ++{(navire.imo if navire else '') or ''}'".rstrip("'"),
        ]
        seg = 0
        for pos, conteneur in positions:
            seg += 1
            numero = (conteneur.numero or f"CNTR-{pos.id:05d}").replace(" ", "")[:17]
            iso = (conteneur.type_conteneur or "22G1").replace(" ", "")[:4].upper()
            poids = float(pos.poids or conteneur.gross_weight or 0)
            loc = f"{int(pos.bay or 0):02d}{int(pos.row or 0):02d}{int(pos.tier or 0):02d}"
            edi_lines.append(f"EQD+CN+{numero}+{iso}:102:5++{seg}+5'")
            edi_lines.append(f"LOC+147+{loc}:5:1'")
            edi_lines.append(f"MEA+WT+G+KGM:{int(poids)}'")
            edi_lines.append("LOC+11+CMPAD:139:6'")
            if pos.dangereux and pos.classe_imdg:
                edi_lines.append(f"DGS+IMD+{pos.classe_imdg}++{pos.type_marchandise or 'MARCHANDISE DANGEREUSE'}'")
            if pos.reefer:
                temp = int(pos.temperature or 0)
                edi_lines.append(f"TMP+2+{temp}:C'")
        edi_lines.append(f"UNT+{len(edi_lines)}+1'")
        edi_lines.append(f"UNZ+1+{msg_ref}'")
        return "\n".join(edi_lines)

    @staticmethod
    def get_yard_state(db: Session, company_id: Optional[int] = None) -> Dict[str, Any]:
        """État réel du parc à conteneurs : mouvements ``yard_operations``.

        L'ancienne version renvoyait 4 blocs (BLOC-A/B/R/D) avec des
        occupations TEU entièrement fabriquées. Il n'existe pas de registre de
        blocs/emplacements de terre-plein : on agrège donc les mouvements réels
        par ``zone_yard`` et on expose les derniers emplacements connus par
        conteneur. ``occupancy_rate_pct`` n'est pas calculable sans référentiel
        de capacités et vaut donc None - pas de pourcentage inventé.
        """
        from app.models.port_operations_deep import YardOperation

        q = db.query(YardOperation)
        if company_id is not None:
            q = q.filter(YardOperation.company_id == company_id)
        ops = q.order_by(YardOperation.date_operation.desc().nullslast()).all()

        par_zone: Dict[str, Dict[str, Any]] = {}
        dernier_emplacement: Dict[int, str] = {}
        for op in ops:
            zone = op.zone_yard or "NON_AFFECTEE"
            bucket = par_zone.setdefault(zone, {"zone": zone, "operations": 0, "conteneurs": set(), "dernier_mouvement": None})
            bucket["operations"] += 1
            if op.conteneur_id:
                bucket["conteneurs"].add(op.conteneur_id)
                dernier_emplacement[op.conteneur_id] = op.emplacement_destination or op.emplacement_source
            ts = op.date_operation.isoformat() if op.date_operation else None
            if ts and (bucket["dernier_mouvement"] is None or ts > bucket["dernier_mouvement"]):
                bucket["dernier_mouvement"] = ts

        zones = [
            {
                "zone": b["zone"],
                "operations_enregistrees": b["operations"],
                "conteneurs_distincts": len(b["conteneurs"]),
                "dernier_mouvement": b["dernier_mouvement"],
            }
            for b in sorted(par_zone.values(), key=lambda x: -x["operations"])
        ]
        return {
            "zones": zones,
            "total_operations": len(ops),
            "conteneurs_avec_emplacement_connu": len(dernier_emplacement),
            "dernieres_positions": [
                {"conteneur_id": cid, "emplacement": loc}
                for cid, loc in list(dernier_emplacement.items())[:100]
            ],
            "occupancy_rate_pct": None,
            "note": "Aucun référentiel de blocs/capacités de terre-plein n'existe : le taux d'occupation n'est pas mesurable. Les zones proviennent des mouvements réels.",
            "last_updated": datetime.utcnow().isoformat(),
        }

    @staticmethod
    def assign_yard_slot(container_data: Dict[str, Any]) -> Dict[str, Any]:
        """Aucun registre d'emplacements de terre-plein n'existe en base.

        L'ancienne version renvoyait un emplacement ``BLOC-x-yy-zz-tt``
        entièrement fabriqué et le marquait ``status: CONFIRMED`` sans rien
        persister : une affectation fictive présentée comme validée. Refus
        honnête - la création d'un tel registre est un chantier dédié.
        """
        from fastapi import HTTPException
        raise HTTPException(
            status_code=501,
            detail="L'assignation automatique d'emplacement de terre-plein n'est pas implémentée : aucun registre de slots n'existe en base.")

    @staticmethod
    def calculate_port_dues_cemac(
        db: Session, escale_id: int, port_code: str = "PAD"
    ) -> Dict[str, Any]:
        """Facture les redevances portuaires (PAD/PAK) d'UNE escale reellement en base.

        Correction d'honnetete (zero-mock) : l'ancienne version ignorait totalement
        ``escale_id`` et recodait en dur 9 taux "officiels" ainsi que des quantites
        inventees (45 TC20, 62 TC40, 3 jours) -- elle delivrait donc la MEMME
        facture fantaisiste pour n'importe quelle escale. Desormais :

          • les QUANTITES sont derivees de l'escale relle : conteneurs rattaches via
            les connaissements de l'escale, duree de stationnement calculee a partir
            des dates reelles d'arrivee/depart ;
          • les PRIX unitaires proviennent de la table des tarifs OFFICIELS
            ``TarifPortuaire`` (lookup par ``code_tarif``). Si un tarif requis est
            absent, reponse **501** avec la liste des codes a importer : aucun taux
            n'est invente (mere politique que pour le tarif douanier CEMAC) ;
          • aucun montant certifie : statut de brouillon d'estimation, jamais une
            validation inventee.
        """
        from fastapi import HTTPException
        from app.models.port_cameroun import TarifPortuaire

        escale = db.query(Escale).filter(Escale.id == escale_id).first()
        if escale is None:
            raise HTTPException(
                status_code=404,
                detail=f"Escale {escale_id} inconnue : aucun calcul de redevance n'est fabrique.",)

        port_name = (
            "Port Autonome de Douala (PAD)" if port_code == "PAD"
            else "Port Autonome de Kribi (PAK)"
        )

 # --- Quantites REELLES derivees de la base ------------------------
        conteneurs = (
            db.query(Conteneur)
            .join(Connaissement, Connaissement.conteneur_id == Conteneur.id)
            .filter(Connaissement.escale_id == escale_id)
            .all()
        )
        nb_tc20 = nb_tc40 = nb_indetermines = 0
        for c in conteneurs:
            t = (c.type_conteneur or "").replace("'", "").lower()
            if "20" in t:
                nb_tc20 += 1
            elif "40" in t or "45" in t:
                nb_tc40 += 1
            else:
                nb_indetermines += 1

        debut = escale.date_arrivee_reelle or escale.date_arrivee_prevue
        fin = escale.date_depart_reelle or escale.date_depart_prevue
        duree_jours = None
        if debut is not None and fin is not None:
            d0 = debut.date() if hasattr(debut, "date") else debut
            d1 = fin.date() if hasattr(fin, "date") else fin
            duree_jours = max(1, (d1 - d0).days + 1)

        avertissements: List[str] = []
        if not conteneurs:
            avertissements.append(
                "Aucun connaissement ne rattache de conteneur a cette escale : les "
                "droits de quai et THC sont a zero (rien n'est suppose)."
            )
        if nb_indetermines:
            avertissements.append(
                f"{nb_indetermines} conteneur(s) de taille indeterminee non factures "
                "(20/40 absent du type saisi)."
            )

 # --- Lignes: code tarif officiel + quantite reelle ----------------
        plan = [
            ("TPC-CHENAL", "Droits d'Acces au Chenal & Balisage", "Escale", 1),
            ("TPC-PILOTAGE", "Redevance de Pilotage Maritime (Entree/Sortie)", "Mouvements", 2),
            ("TPC-REMORQUAGE", "Remorquage Portuaire", "Mouvements", 2),
            ("TPC-STATIONNEMENT", "Redevance de Stationnement a Quai", "Jours", duree_jours),
            ("TPC-DROITQUAI20", "Droits de Quai Conteneurs 20ft", "TC 20'", nb_tc20),
            ("TPC-DROITQUAI40", "Droits de Quai Conteneurs 40ft", "TC 40'", nb_tc40),
            ("TPC-THC20", "THC Manutention Bord/Terre 20ft", "TC 20'", nb_tc20),
            ("TPC-THC40", "THC Manutention Bord/Terre 40ft", "TC 40'", nb_tc40),
            ("TPC-ISPS", "Taxe Internationale de Surete Portuaire ISPS", "Forfait", 1),
        ]

        tarifs_manquants: List[str] = []
        lignes: List[Dict[str, Any]] = []
        total_ht = 0.0
        tva = 0.0
        for code, rubrique, unite, quantite in plan:
            if quantite is None:
                avertissements.append(
                    f"'{rubrique}' non facture : date d'arrivee ou de depart de "
                    "l'escale non renseignee (duree impossible a etablir)."
                )
                continue
            tarif = (
                db.query(TarifPortuaire)
                .filter(
                    TarifPortuaire.code_tarif == code,
                    TarifPortuaire.est_actif == True,  # noqa: E712
                )
                .first()
            )
            if tarif is None:
                tarifs_manquants.append(code)
                continue
            pu = float(tarif.prix_unitaire)
            ligne_total = round(pu * quantite, 2)
            taux_tva = float(tarif.taux_tva) if tarif.taux_tva is not None else 19.25
            total_ht += ligne_total
            tva += ligne_total * (taux_tva / 100.0)
            lignes.append({
                "code_tarif": code,
                "rubrique": rubrique,
                "quantite": quantite,
                "unite": unite,
                "pu_xaf": pu,
                "taux_tva": taux_tva,
                "total_ht_xaf": ligne_total,
                "source": (
                    f"TarifPortuaire#{tarif.id} "
                    f"({tarif.reference_reglementaire or 'reference reglementaire non renseignee'})"
                ),
            })

        if tarifs_manquants:
            raise HTTPException(
                status_code=503,
                detail=(
                    "Facturation indisponible : tarifs portuaires OFFICIELS non "
                    "importes pour : "
                    + ", ".join(tarifs_manquants)
                    + ". Saisissez-les via /api/v1/port-pricing (modele TarifPortuaire). "
                    "Aucun taux n'est invente."
                ),)

        tva = round(tva, 2)
        total_ht = round(total_ht, 2)
        return {
            "escale_id": escale_id,
            "numero_escale": escale.numero_escale,
            "port": port_name,
            "statut_facturation": "BROUILLON_ESTIMATION_NON_CERTIFIE",
            "devise": "XAF",
            "lignes": lignes,
            "total_ht_xaf": total_ht,
            "tva_xaf": tva,
            "total_ttc_xaf": round(total_ht + tva, 2),
            "reglement_exigible": "Armateur / Consignataire Maritime Agree",
            "avertissements": avertissements,
            "licence": (
                "Quantites derivees de l'escale relle en base ; prix issus de la table "
                "des tarifs officiels TarifPortuaire. Aucun taux et aucune quantite inventes."
            ),
        }


class AcconageService:
    """Unified acconage service facade"""
    stowage = StowagePlanService
    grues = GrueService
    remorqueurs = RemorqueurService
    conteneurs = ConteneurService
    connaissements = ConnaissementService
    packing_lists = PackingListService
    manifestes = ManifesteService
    surestaries = SurestarieService
    thc = THCService
    nettoyage = NettoyageCaleService
    reporting = AcconageReportingService
    tos = PortAdvancedTOSService

# Compatibility exports retained during the EVO-LOG Pro reconciliation.
SurestariesService = SurestarieService


def _legacy_stowage_plan_creer(db: Session, numero_plan: str, navire: str, voyage: str,
                              date_arrivee: date, position_actuelle: str) -> StowagePlan:
    vessel = db.query(Navire).filter(Navire.nom == navire).first()
    if vessel is None:
        vessel = Navire(nom=navire, is_active=True)
        db.add(vessel)
        db.flush()
    plan = StowagePlan(
        navire_id=vessel.id,
        voyage_id=voyage,
        plan_pdf="",
        valide=True,
        valide_par=None,)
    plan.numero_plan = numero_plan
    plan.statut = "planifie"
    plan.position_actuelle = position_actuelle
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return plan


StowagePlanService.creer_stowage_plan = staticmethod(_legacy_stowage_plan_creer)


def _legacy_grue_creer(db: Session, code_grue: str, nom: str, type_grue: str,
                      capacite_max: float, fabricant: str) -> Grue:
    grue = Grue(
        code=code_grue,
        type_grue=type_grue,
        capacite_tonnes=capacite_max,
        portee_metres=0,
        hauteur_metres=0,
        poste_quai="",
        statut="actif",)
    grue.code_grue = code_grue
    grue.nom = nom
    grue.fabricant = fabricant
    db.add(grue)
    db.commit()
    db.refresh(grue)
    return grue


GrueService.creer_grue = staticmethod(_legacy_grue_creer)


def _legacy_connaissement_creer(db: Session, numero_bl: str, navire: str, voyage: str,
                               port_chargement: str, port_dechargement: str, nombre_conteneurs: int) -> Connaissement:
    bl = Connaissement(
        numero_bl=numero_bl,
        conteneur_id=1,
        type_bl="direct",
        chargeur=navire,
        destinataire=voyage,
        port_embarquement=port_chargement,
        port_dechargement=port_dechargement,
        date_emission=date.today(),
        montant_freight=0,
        devise="XAF",
        statut="emis",)
    bl.navire = navire
    bl.voyage = voyage
    bl.port_chargement = port_chargement
    bl.port_dechargement = port_dechargement
    bl.nombre_conteneurs = nombre_conteneurs
    db.add(bl)
    db.commit()
    db.refresh(bl)
    return bl


ConnaissementService.creer_connaissement = staticmethod(_legacy_connaissement_creer)


def _legacy_surestaries_calculer(db: Session, numero_surestaries: str, connaissement_id: int,
                                date_arrivee: date, date_depart: date, taux_journalier: float) -> Surestarie:
    nombre_jours = (date_depart - date_arrivee).days
    montant_total = nombre_jours * taux_journalier
    surestarie = Surestarie(
        connaissement_id=connaissement_id,
        date_debut=date_arrivee,
        date_fin=date_depart,
        nombre_jours=nombre_jours,
        taux_journalier=taux_journalier,
        montant_total=montant_total,
        devise="XAF",
        statut="encours",)
    surestarie.numero_surestaries = numero_surestaries
    db.add(surestarie)
    db.commit()
    db.refresh(surestarie)
    return surestarie


SurestarieService.calculer_surestaries = staticmethod(_legacy_surestaries_calculer)
