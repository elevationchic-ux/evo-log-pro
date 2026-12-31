"""B2B service - B2B Portal functionality for multi-tenant SAAS"""
from datetime import datetime, date
from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_, func
from app.models.tenant import B2BPortal, Company
from app.models.user import User
from app.models.tiers import Client
from app.models.finance import Facture
from app.models.transport import Mission
from app.models.new_k_modules import CotationDevis
from app.models.chat import EnterpriseChatMessage
from app.models.advanced_crud import TenantAPIKey
import hashlib
import secrets


class B2BService:
    """B2B Portal service"""
    
    @staticmethod
    def get_client_data(db: Session, company_id: int):
        """Get data scoped to a specific company (B2B isolation)"""
        company = db.query(Company).filter(Company.id == company_id).first()
        if not company:
            raise ValueError("Company non trouvée")
        
        return {
            "company": {
                "id": company.id,
                "nom": company.nom,
                "code": company.code,
                "logo_url": company.logo_url,
                "subdomain": company.subdomain
            },
            "portal": db.query(B2BPortal).filter(B2BPortal.company_id == company_id).first()
        }
    
    @staticmethod
    def get_client_invoices(db: Session, company_id: int):
        """Get invoices for a specific company (B2B isolation)"""
        return db.query(Facture).filter(Facture.company_id == company_id).all()
    
    @staticmethod
    def get_client_shipments(db: Session, company_id: int):
        """Get shipments for a specific company (B2B isolation)"""
        if not hasattr(Mission, "company_id"):
            raise ValueError("Le modèle des missions ne supporte pas encore l'isolation par société")
        return db.query(Mission).filter(Mission.company_id == company_id).all()
    
    @staticmethod
    def get_client_stats(db: Session, company_id: int):
        """Get statistics for a specific company (B2B isolation)"""
        company = db.query(Company).filter(Company.id == company_id).first()
        if not company:
            raise ValueError("Company non trouvée")
        
        return {
            "company_id": company_id,
            "utilisateur_quota": f"{company.current_users}/{company.max_users}",
            "stockage_quota": f"{company.current_storage_mb}/{company.max_storage_mb}MB",
            "api_quota": f"{company.current_apis_today}/{company.max_apis_per_day}",
            "subscription_end": company.subscription_end
        }


class DevisService:
    """Quote/Devis service for B2B"""
    
    @staticmethod
    def creer_devis(
        db: Session,
        company_id: int,
        numero_devis: str,
        client_id: int,
        montant_estime: float,
        date_validite: date
    ):
        """Create a quote for B2B"""
        if montant_estime is None or montant_estime < 0:
            raise ValueError("Montant du devis invalide")
        client = db.query(Client).filter(
            Client.id == client_id,
            Client.company_id == company_id,
        ).first()
        if not client:
            raise ValueError("Client introuvable dans cette organisation")
        if db.query(CotationDevis).filter(
            CotationDevis.company_id == company_id,
            CotationDevis.reference == numero_devis,
        ).first():
            raise ValueError("Numero de devis deja utilise")

        quote = CotationDevis(
            company_id=company_id,
            reference=numero_devis,
            client_nom=client.name,
            client_id=client.id,
            origine="",
            destination="",
            nature_fret="",
            montant_estime_xaf=float(montant_estime),
            statut="SOUMIS",
        )
        db.add(quote)
        db.commit()
        db.refresh(quote)
        return quote


class ChatSupportService:
    """Chat support service for B2B"""
    
    @staticmethod
    def envoyer_message(
        db: Session,
        company_id: int,
        utilisateur_id: int,
        message: str
    ):
        """Send a chat message for B2B support"""
        content = str(message or "").strip()
        if not content:
            raise ValueError("Le message est requis")
        user = db.query(User).filter(
            User.id == utilisateur_id,
            User.company_id == company_id,
        ).first()
        if not user:
            raise ValueError("Utilisateur introuvable dans cette organisation")
        row = EnterpriseChatMessage(
            company_id=company_id,
            sender_id=utilisateur_id,
            channel_type="b2b_support",
            content=content,
            sender_name_snapshot=user.full_name or user.username,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return row


class B2BAPIService:
    """B2B API service for external integrations"""
    
    @staticmethod
    def generer_api_key(db: Session, company_id: int):
        """Generate API key for B2B access"""
        company = db.query(Company).filter(Company.id == company_id).first()
        if not company:
            raise ValueError("Company non trouvée")
        api_key = f"b2b_{secrets.token_urlsafe(32)}"
        key_hash = hashlib.sha256(api_key.encode("utf-8")).hexdigest()
        row = TenantAPIKey(
            company_id=company_id,
            organization_id=getattr(company, "organization_id", None),
            key_name="B2B API",
            key_prefix=api_key[:16],
            key_hash=key_hash,
            active=True,
        )
        db.add(row)
        db.commit()
        db.refresh(row)
        return {
            "company_id": company_id,
            "api_key": api_key,
            "statut": "actif",
            "date_creation": datetime.utcnow()
        }


class B2BReportingService:
    """B2B Reporting service - Personalized reports for companies"""
    
    @staticmethod
    def rapport_personnalise(db: Session, company_id: int, type_rapport: str):
        """Generate personalized report for a company"""
        company = db.query(Company).filter(Company.id == company_id).first()
        if not company:
            raise ValueError("Company non trouvée")
        
        if type_rapport not in {"activite", "financier"}:
            raise ValueError(f"Type de rapport non supporté: {type_rapport}")

        invoices = db.query(Facture).filter(Facture.company_id == company_id).all()
        kpis: Dict[str, Any] = {
            "factures": len(invoices),
            "chiffre_affaires": sum((invoice.montant_ttc or 0) for invoice in invoices),
            "factures_impayees": sum(
                1 for invoice in invoices
                if getattr(invoice.statut, "value", invoice.statut) not in {"payee", "PAYEE"}
            ),
        }
        if type_rapport == "activite":
            kpis["livraisons"] = len(B2BService.get_client_shipments(db, company_id))

        return {
            "company_id": company_id,
            "nom": company.nom,
            "type_rapport": type_rapport,
            "periode": "courante",
            "kpis": kpis,
            "graphiques": {},
            "date_generation": datetime.utcnow(),
        }
