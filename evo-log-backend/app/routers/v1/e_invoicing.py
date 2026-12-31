import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from pydantic import BaseModel, Field

from app.database import get_db
from app.utils.tenant import get_current_tenant_context, TenantContext, require_module_access
from app.models.advanced_crud import EInvoiceSignature

router = APIRouter()


class EInvoiceSignRequestSchema(BaseModel):
    invoice_number: str = Field(..., example="EVO-INV-2026-0045")
    client_niu: str = Field(..., example="M081912345678A")
    total_ht: float = Field(..., ge=0, allow_inf_nan=False, example=1000000.0)
    total_tva: float = Field(..., ge=0, allow_inf_nan=False, example=192500.0)
    total_ttc: float = Field(..., ge=0, allow_inf_nan=False, example=1192500.0)


def _canonical(payload: EInvoiceSignRequestSchema) -> str:
    """Chaine normalisee deterministe (seule source de l'empreinte)."""
    values = [
        payload.invoice_number.strip(),
        payload.client_niu.strip(),
        f"{payload.total_ht:.2f}",
        f"{payload.total_tva:.2f}",
        f"{payload.total_ttc:.2f}",
    ]
    return json.dumps(values, ensure_ascii=False, separators=(",", ":"))


def _legacy_canonical(payload: EInvoiceSignRequestSchema) -> str:
    """Ancien encodage, conserve pour rendre les sceaux deja emis idempotents."""
    return "|".join([
        payload.invoice_number.strip(),
        payload.client_niu.strip(),
        f"{payload.total_ht:.2f}",
        f"{payload.total_tva:.2f}",
        f"{payload.total_ttc:.2f}",
    ])


def _same_invoice_content(record: EInvoiceSignature, payload: EInvoiceSignRequestSchema) -> bool:
    return (
        (record.invoice_number or "").strip() == payload.invoice_number.strip()
        and (record.client_niu or "").strip() == payload.client_niu.strip()
        and f"{record.total_ht or 0:.2f}" == f"{payload.total_ht:.2f}"
        and f"{record.total_tva or 0:.2f}" == f"{payload.total_tva:.2f}"
        and f"{record.total_ttc or 0:.2f}" == f"{payload.total_ttc:.2f}"
    )


@router.post("/sign-invoice", dependencies=[Depends(require_module_access("finance"))])
def sign_normalized_e_invoice(
    payload: EInvoiceSignRequestSchema,
    context: TenantContext = Depends(get_current_tenant_context),
    db: Session = Depends(get_db),):
    """Sceau d'integrite SHA-256 REEL calcule sur le contenu normalise, persiste
    dans un registre verifiable.

    Portee honnete : l'empreinte est un sceau d'integrite local. Ce routeur ne
    transmet pas les donnees au connecteur DGI ; le sceau n'est donc jamais
    presente comme fiscalement opposable."""
    content = _canonical(payload)
    fiscal_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()

    existing = db.query(EInvoiceSignature).filter(
        EInvoiceSignature.fiscal_hash == fiscal_hash
    ).first()
    if not existing:
        legacy_hash = hashlib.sha256(_legacy_canonical(payload).encode("utf-8")).hexdigest()
        legacy_record = db.query(EInvoiceSignature).filter(
            EInvoiceSignature.fiscal_hash == legacy_hash
        ).first()
        if legacy_record and _same_invoice_content(legacy_record, payload):
            existing = legacy_record
    if existing:
        return {
            "invoice_number": existing.invoice_number,
            "fiscal_hash": existing.fiscal_hash,
            "algorithm": existing.algorithm,
            "provider": "local",
            "statut": "scelle",
            "opposable_dgi": False,
            "deja_scelle": True,
        }

    rec = EInvoiceSignature(
        organization_id=context.organization_id,
        invoice_number=payload.invoice_number,
        client_niu=payload.client_niu,
        total_ht=payload.total_ht,
        total_tva=payload.total_tva,
        total_ttc=payload.total_ttc,
        fiscal_hash=fiscal_hash,
        algorithm="SHA-256",
        provider="local",
        statut="scelle",)
    db.add(rec)
    db.commit()
    db.refresh(rec)
    return {
        "invoice_number": rec.invoice_number,
        "fiscal_hash": rec.fiscal_hash,
        "algorithm": rec.algorithm,
        "provider": "local",
        "statut": "scelle",
        "opposable_dgi": False,
        "note": "Sceau d'integrite local ; aucune transmission DGI n'a ete effectuee.",
    }


@router.get("/verify/{fiscal_hash}")
def verify_e_invoice(fiscal_hash: str, db: Session = Depends(get_db)):
    """Verification HONNETE contre le registre reel : renvoie VALID uniquement si
    l'empreinte a ete emise et persistee. Un hash inconnu renvoie INVALID (plus de
    « toujours VALID »)."""
    h = (fiscal_hash or "").strip().lower()
    rec = db.query(EInvoiceSignature).filter(EInvoiceSignature.fiscal_hash == h).first()
    if not rec:
        return {
            "fiscal_hash": fiscal_hash,
            "statut": "INVALID",
            "valide": False,
            "motif": "Empreinte absente du registre des factures scellees.",
        }
    return {
        "fiscal_hash": rec.fiscal_hash,
        "statut": "VALID",
        "valide": True,
        "algorithm": rec.algorithm,
        "provider": "local",
        "signed_at": rec.signed_at.isoformat() if rec.signed_at else None,
        "opposable_dgi": False,
    }
