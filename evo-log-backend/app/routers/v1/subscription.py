from fastapi import APIRouter, Depends, HTTPException, status, Request
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict, Field
from typing import Optional, Dict, Any, List, Literal
import hmac
import hashlib

from app.database import get_db
from app.models.user import User
from app.utils.tenant import get_current_tenant_context, TenantContext

router = APIRouter()

PLANS_CATALOG = {
    "FREE_TRIAL": {
        "name": "Essai Gratuit 14 Jours",
        "price_xaf_monthly": 0,
        "max_users": 5,
        "features": ["Transport", "WMS Magasin", "Finance de base", "Support Email"],
        "allowed_modules": ["transport", "magasin", "finance", "master-data", "qhse"]
    },
    "STARTER": {
        "name": "Formule Starter PME",
        "price_xaf_monthly": 150000,
        "max_users": 15,
        "features": ["Transport Complete", "WMS Magasin", "Finance & Facturation", "Acconage & Douane", "Support prioritaire 5/7"],
        "allowed_modules": ["transport", "magasin", "finance", "master-data", "qhse", "documents", "acconage", "cotations", "douane", "rh"]
    },
    "BUSINESS": {
        "name": "Formule Business Enterprise",
        "price_xaf_monthly": 450000,
        "max_users": 50,
        "features": ["Tout le Cœur ERP", "GED complète", "Offline-first PWA", "IA prédictive & FuelGuard", "Support 24/7"],
        "allowed_modules": ["transport", "magasin", "finance", "parc", "master-data", "qhse", "documents", "acconage", "maintenance", "fuelguard", "cotations", "douane", "rh", "procurement", "bi", "collaboration", "sectoral"]
    },
    "ENTERPRISE": {
        "name": "Formule Sur-Mesure",
        "price_xaf_monthly": 950000,
        "max_users": 500,
        "features": ["Accès Illimité", "IoT & Télématique", "Bourse de Fret & Blockchain", "SLA 99.9% garanti", "Account Manager Dédié"],
        "allowed_modules": ["*"]
    }
}

class UpgradePlanSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_plan: str = Field(..., example="BUSINESS")
    billing_cycle: Literal["MONTHLY", "ANNUAL"] = Field("MONTHLY", example="MONTHLY")


def require_organization_admin(
    context: TenantContext = Depends(get_current_tenant_context),
) -> TenantContext:
    """Require an administrator belonging to the active Organization tenant."""
    org = context.organization
    user = context.user
    if not org:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="An active Organization tenant context is required.",
        )

    level = getattr(user, "effective_role_level", getattr(user, "role_level", 99))
    if getattr(user, "is_superuser", False) or level == 0:
        return context
    if user.organization_id != org.id or level > 1:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access reserved for the active Organization administrator.",
        )
    return context


def _require_linked_subscription_checkout() -> None:
    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=(
            "Le webhook Mobile Money n'est pas raccordé à un checkout et à une "
            "transaction de souscription vérifiable. Aucun abonnement n'a été activé."
        ),
    )


@router.get("/plans")
def get_plans_catalog():
    """Retrieve available SaaS subscription plan tiers and pricing."""
    return {"status": "success", "plans": PLANS_CATALOG}

@router.get("/current")
def get_current_subscription(
    context: TenantContext = Depends(get_current_tenant_context),
    db: Session = Depends(get_db)
):
    """Retrieve active tenant's subscription status, metrics, and plan limits."""
    org = context.organization
    if not org:
        raise HTTPException(status_code=400, detail="No active Organization tenant context.")

    user_count = db.query(User).filter(User.organization_id == org.id).count()
    plan_info = PLANS_CATALOG.get(org.plan, PLANS_CATALOG["STARTER"])

    return {
        "organization_id": org.id,
        "organization_name": org.name,
        "plan": org.plan,
        "plan_details": plan_info,
        "status": org.status,
        "is_active": org.is_active,
        "max_users": org.max_users,
        "active_users": user_count,
        "subscription_expires_at": org.subscription_expires_at,
        "allowed_modules": org.allowed_modules
    }

@router.post("/upgrade")
def upgrade_subscription(
    payload: UpgradePlanSchema,
    context: TenantContext = Depends(require_organization_admin),
    db: Session = Depends(get_db)
):
    """Self-service upgrade or renewal of SaaS subscription plan.

    Réservé à l'administrateur du tenant (contexte tenant authentifié).
    Le changement de plan est facturé via la facturation périodique EVO-LOG ;
    les activations déclenchées par paiement Mobile Money passent uniquement
    par /webhook/mobile-money (signature HMAC vérifiée).
    """
    org = context.organization
    if not org:
        raise HTTPException(status_code=400, detail="No active Organization tenant context.")

    if payload.target_plan not in PLANS_CATALOG:
        raise HTTPException(status_code=400, detail=f"Invalid target plan '{payload.target_plan}'")

    raise HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail=(
            "Le paiement/checkout de souscription n'est pas implemente. "
            "Aucun changement de plan n'a ete applique ; l'activation doit "
            "attendre une confirmation de paiement verifiee."
        ),
    )

@router.post("/webhook/mobile-money")
async def mobile_money_webhook(request: Request, db: Session = Depends(get_db)):
    """Webhook listener for Orange Money & MTN Mobile Money payment confirmations.

    SÉCURITÉ (2026-09 correction) : l'ancien code activait un abonnement sur
    simple POST {"status":"SUCCESS"} sans vérifier l'origine de la demande.
    Désormais :
    1. Fail-closed : sans secret configuré, le webhook refuse tout (503).
    2. Signature HMAC-SHA256 du corps brut, comparée en temps constant.
    3. L'activation reste désactivée tant qu'aucun checkout de souscription
       idempotent n'est raccordé à une transaction vérifiée.
    """
    from app.core.config import settings

    secret = settings.MOBILE_MONEY_WEBHOOK_SECRET
    if not secret:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Webhook de paiement désactivé : MOBILE_MONEY_WEBHOOK_SECRET non "
                "configuré. Aucune activation d'abonnement ne sera traitée sans "
                "vérification de signature."
            ),)

    body = await request.body()
    provided_sig = (
        request.headers.get("X-Momo-Signature")
        or request.headers.get("X-Provider-Signature")
        or ""
    )
    expected_sig = hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    if not provided_sig or not hmac.compare_digest(provided_sig.lower(), expected_sig):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Signature du webhook absente ou invalide.",)

    _require_linked_subscription_checkout()
