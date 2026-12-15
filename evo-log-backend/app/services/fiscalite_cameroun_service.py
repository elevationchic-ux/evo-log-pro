"""Cameroon Taxation Service - IRPP, IS, TCF, TDR, Complete OHADA"""
from datetime import datetime, date, timedelta
from typing import Dict, Any, Optional
from sqlalchemy.orm import Session
from app.models.fiscalite_cameroun import ImpotCameroun, DeclarationFiscale, PaiementLocal, ContratFiscal, RetenueSourceCameroun as RetenueSource


class FiscaliteCamerounService:
    """Cameroon Taxation Service"""
    
    @staticmethod
    def calculer_impot(
        db: Session,
        type_impot: str,
        base_calcul: float,
        type_base: str
    ) -> Dict[str, Any]:
        """Calculer impôt selon type et base"""
        impot = db.query(ImpotCameroun).filter(
            ImpotCameroun.code == type_impot,
            ImpotCameroun.est_actif == True
        ).first()
        
        if not impot:
            raise ValueError(f"Impôt {type_impot} non trouvé")
        
        montant = base_calcul * (impot.taux / 100)
        
 # Minimum tax for certain types
        if impot.taux_minimum and montant < impot.taux_minimum:
            montant = impot.taux_minimum
        
        return {
            "type_impot": type_impot,
            "designation": impot.designation,
            "base_calcul": base_calcul,
            "type_base": type_base,
            "taux": impot.taux,
            "montant_du": montant,
            "devise": "XAF"
        }
    
    @staticmethod
    def creer_declaration_fiscale(
        db: Session,
        company_id: int,
        type_impot: str,
        periode_debut: date,
        periode_fin: date,
        chiffre_affaires: float,
        benefice: float
    ) -> DeclarationFiscale:
        """Créer déclaration fiscale"""
 # Calculate tax amount
        if type_impot == "IS":
            base = benefice
            type_base = "BENEFICE"
        elif type_impot == "TCA":
            base = chiffre_affaires
            type_base = "CA"
        else:
            base = chiffre_affaires
            type_base = "CA"
        
        calcul = FiscaliteCamerounService.calculer_impot(db, type_impot, base, type_base)
        
        declaration = DeclarationFiscale(
            company_id=company_id,
            type_impot=type_impot,
            periode_debut=periode_debut,
            periode_fin=periode_fin,
            chiffre_affaires=chiffre_affaires,
            benefice=benefice,
            montant_du=calcul["montant_du"],
            reste_a_payer=calcul["montant_du"],
            reference_declaration=f"DEC-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            statut="en_attente"
        )
        db.add(declaration)
        db.commit()
        db.refresh(declaration)
        return declaration
    
    @staticmethod
    def soumettre_declaration(db: Session, declaration_id: int) -> DeclarationFiscale:
        """Soumettre déclaration à l'administration fiscale"""
        declaration = db.query(DeclarationFiscale).filter(DeclarationFiscale.id == declaration_id).first()
        if not declaration:
            raise ValueError("Déclaration non trouvée")
        
        declaration.statut = "soumis"
        declaration.date_soumission = date.today()
        db.commit()
        db.refresh(declaration)
        return declaration
    
    @staticmethod
    def valider_declaration(db: Session, declaration_id: int, agent_fiscal: str) -> DeclarationFiscale:
        """Valider déclaration par l'administration fiscale"""
        declaration = db.query(DeclarationFiscale).filter(DeclarationFiscale.id == declaration_id).first()
        if not declaration:
            raise ValueError("Déclaration non trouvée")
        
        declaration.statut = "valide"
        declaration.date_validation = date.today()
        declaration.agent_fiscal = agent_fiscal
        db.commit()
        db.refresh(declaration)
        return declaration
    
    @staticmethod
    def payer_declaration(db: Session, declaration_id: int, montant: float) -> DeclarationFiscale:
        """Payer déclaration fiscale"""
        declaration = db.query(DeclarationFiscale).filter(DeclarationFiscale.id == declaration_id).first()
        if not declaration:
            raise ValueError("Déclaration non trouvée")
        
        declaration.montant_paye += montant
        declaration.reste_a_payer = declaration.montant_du - declaration.montant_paye
        
        if declaration.reste_a_payer <= 0:
            declaration.statut = "paye"
            declaration.date_paiement = date.today()
        
        db.commit()
        db.refresh(declaration)
        return declaration
    
    @staticmethod
    def creer_retenue_source(
        db: Session,
        company_id: int,
        type_retenue: str,
        montant_brut: float,
        beneficiaire: str,
        numero_contribuable: str,
        taux_retenue: Optional[float] = None
    ) -> RetenueSource:
        """Créer retenue à la source.

        Le taux N'EST PAS deviné : le barème de retenue à la source DGI
        n'est pas paramétré en base. L'appelant doit fournir
        ``taux_retenue`` (fraction 0.15 ou pourcentage 15)."""
        if taux_retenue is None:
            raise ValueError(
                "Taux de retenue requis : aucun barème DGI paramétré. "
                "Saisir taux_retenue explicitement (ex. 15 pour 15 %)."
            )
        taux = float(taux_retenue)
        if taux > 1:
            taux = taux / 100.0
        if not (0 < taux <= 1):
            raise ValueError("taux_retenue doit être compris entre 0 et 100 %.")
        montant_retenue = montant_brut * taux
        montant_net = montant_brut - montant_retenue
        
        retenue = RetenueSource(
            company_id=company_id,
            type_retenue=type_retenue,
            montant_brut=montant_brut,
            taux_retenue=taux,
            montant_retenue=montant_retenue,
            montant_net=montant_net,
            beneficiaire=beneficiaire,
            numero_contribuable=numero_contribuable,
            date_operation=date.today(),
            reference_paiement=f"RS-{datetime.now().strftime('%Y%m%d%H%M%S')}",
            statut="declare"
        )
        db.add(retenue)
        db.commit()
        db.refresh(retenue)
        return retenue
    
    @staticmethod
    def verser_retenue(db: Session, retenue_id: int) -> RetenueSource:
        """Verser retenue à l'administration fiscale"""
        retenue = db.query(RetenueSource).filter(RetenueSource.id == retenue_id).first()
        if not retenue:
            raise ValueError("Retenue non trouvée")
        
        retenue.statut = "verse"
        retenue.date_versement = date.today()
        db.commit()
        db.refresh(retenue)
        return retenue


class OHADAService:
    """OHADA Accounting Service - Complete implementation"""
    
    @staticmethod
    def calculer_tva_ohada(montant_ht: float, taux_tva: float = 19.25) -> Dict[str, Any]:
        """Calculer TVA OHADA (19.25% standard)"""
        montant_tva = montant_ht * (taux_tva / 100)
        montant_ttc = montant_ht + montant_tva
        
        return {
            "montant_ht": montant_ht,
            "taux_tva": taux_tva,
            "montant_tva": montant_tva,
            "montant_ttc": montant_ttc,
            "devise": "XAF"
        }
    
    @staticmethod
    def calculer_centimes_additionnels(montant: float, taux: Optional[float] = None,
                                       db: Optional[Session] = None) -> Dict[str, Any]:
        """Calculer centimes additionnels sur TVA.

        ``taux`` en pourcentage ; absent = paramètre fiscal configuré
        ``tva_centimes_additionnels`` (fraction), défaut officiel 10 %."""
        if taux is None:
            try:
                from app.services.parametre_fiscal_service import get as _pfget
                taux = float(_pfget(db, "tva_centimes_additionnels", defaut=0.10)) * 100
            except Exception:
                taux = 10.0
        montant_centimes = montant * (float(taux) / 100)
        
        return {
            "montant_base": montant,
            "taux_centimes": taux,
            "montant_centimes": montant_centimes,
            "devise": "XAF"
        }
    
    @staticmethod
    def calculer_is_minimum(db: Session, chiffre_affaires: float) -> Dict[str, Any]:
        """IS minimum (Cameroon).

        Le barème de la cotisation minimale IS n'est pas paramétré de
        façon vérifiable : on refuse de renvoyer un montant inventé."""
        raise ValueError(
            "Barème IS minimum non paramétré : montant non calculable "
            "honnêtement. À renseigner depuis le texte fiscal en vigueur."
        )
    
    @staticmethod
    def _resoudre_exercice(db: Session, exercice: int):
        """``exercice`` = année comptable (ou id d'exercice en repli)."""
        from app.models.finance_ohada import ExerciceComptable
        ex = db.query(ExerciceComptable).filter(ExerciceComptable.annee == exercice).first()
        if ex is None:
            ex = db.query(ExerciceComptable).filter(ExerciceComptable.id == exercice).first()
        if ex is None:
            raise ValueError(f"Aucun exercice comptable pour {exercice}.")
        return ex

    @staticmethod
    def generer_bilan(db: Session, company_id: int, exercice: int) -> Dict[str, Any]:
        """Retourne le Bilan OHADA DÉTAILLÉ persisté pour l'exercice.

        Lève ValueError si aucun bilan n'a été généré (via
        /comptabilite-avance/etats-financiers/bilan) : on ne fabrique
        pas un bilan à zéro."""
        from app.models.finance_ohada import BilanOHADADetaille
        ex = FiscaliteCamerounService._resoudre_exercice(db, exercice)
        bilan = (
            db.query(BilanOHADADetaille)
            .filter(BilanOHADADetaille.exercice_id == ex.id)
            .order_by(BilanOHADADetaille.id.desc())
            .first()
        )
        if bilan is None:
            raise ValueError(
                f"Aucun bilan généré pour l'exercice {ex.annee} : "
                "le générer depuis la comptabilité OHADA."
            )
        return bilan

    @staticmethod
    def generer_compte_resultat(db: Session, company_id: int, exercice: int) -> Dict[str, Any]:
        """Retourne le Compte de Résultat OHADA DÉTAILLÉ persisté."""
        from app.models.finance_ohada import CompteResultatOHADADetaille
        ex = FiscaliteCamerounService._resoudre_exercice(db, exercice)
        cr = (
            db.query(CompteResultatOHADADetaille)
            .filter(CompteResultatOHADADetaille.exercice_id == ex.id)
            .order_by(CompteResultatOHADADetaille.id.desc())
            .first()
        )
        if cr is None:
            raise ValueError(
                f"Aucun compte de résultat généré pour l'exercice {ex.annee} : "
                "le générer depuis la comptabilité OHADA."
            )
        return cr
