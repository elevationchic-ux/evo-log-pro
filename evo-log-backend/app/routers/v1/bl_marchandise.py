"""B/L par marchandise - un navire peut porter plusieurs connaissements,
chacun avec son numero et sa marchandise (code article).

Le customer service declare les B/L a l'arrivee d'un navire ; le
departement acconage les consomme (combien de BL arrivent, pour quelle
marchandise). Monte sous /api/v1/acconage/bl-marchandises.
"""
import random
import string
from datetime import date, datetime
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.permissions import require_perm
from app.core.security import get_current_user
from app.models.user import User
from app.models.acconage import BLMarchandise, Navire, Escale
from app.models.tiers import Client
from app.models.magasin import Article

router = APIRouter(dependencies=[Depends(get_current_user)])


class BLMarchandiseCreate(BaseModel):
    numero_bl: Optional[str] = None
    navire_id: int
    escale_id: Optional[int] = None
    client_id: Optional[int] = None
    article_id: Optional[int] = None
    designation_marchandise: Optional[str] = None
    quantite: Optional[float] = None
    unite: str = "sacs"
    conditionnement: Optional[str] = None
    poids_total_kg: Optional[float] = None
    volume_m3: Optional[float] = None
    nombre_colis: Optional[int] = None
    statut: str = "declare"
    date_emission: Optional[date] = None
    notes: Optional[str] = None


class BLMarchandiseUpdate(BaseModel):
    statut: Optional[str] = None
    quantite: Optional[float] = None
    poids_total_kg: Optional[float] = None
    volume_m3: Optional[float] = None
    nombre_colis: Optional[int] = None
    notes: Optional[str] = None


STATUTS_BL = ("declare", "arrive", "livre", "annule")


def _ref_bl() -> str:
    return f"BL-{datetime.now().strftime('%Y%m%d')}-{''.join(random.choices(string.ascii_uppercase + string.digits, k=5))}"


def _to_dict(b: BLMarchandise) -> dict:
    return {
        "id": b.id,
        "numero_bl": b.numero_bl,
        "navire_id": b.navire_id,
        "navire_nom": b.navire.nom if b.navire else None,
        "escale_id": b.escale_id,
        "client_id": b.client_id,
        "client_nom": b.client.name if b.client else None,
        "article_id": b.article_id,
        "code_article": b.article.code if b.article else None,
        "designation_marchandise": b.designation_marchandise,
        "quantite": float(b.quantite) if b.quantite is not None else None,
        "unite": b.unite,
        "conditionnement": b.conditionnement,
        "poids_total_kg": float(b.poids_total_kg) if b.poids_total_kg is not None else None,
        "volume_m3": float(b.volume_m3) if b.volume_m3 is not None else None,
        "nombre_colis": b.nombre_colis,
        "statut": b.statut,
        "date_emission": b.date_emission.isoformat() if b.date_emission else None,
        "notes": b.notes,
        "created_at": b.created_at.isoformat() if b.created_at else None,
    }


@router.post("/bl-marchandises", status_code=201)
def creer_bl(
    payload: BLMarchandiseCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_perm("acconage.connaissement.create")),
):
    """Declare un B/L de marchandise pour un navire (customer service / acconage)."""
    if not db.query(Navire).filter(Navire.id == payload.navire_id).first():
        raise HTTPException(status_code=404, detail="Navire introuvable")
    if payload.escale_id and not db.query(Escale).filter(Escale.id == payload.escale_id).first():
        raise HTTPException(status_code=404, detail="Escale introuvable")
    if payload.client_id and not db.query(Client).filter(Client.id == payload.client_id).first():
        raise HTTPException(status_code=404, detail="Client introuvable")
    if payload.article_id and not db.query(Article).filter(Article.id == payload.article_id).first():
        raise HTTPException(status_code=404, detail="Article introuvable")
    if payload.statut not in STATUTS_BL:
        raise HTTPException(status_code=400, detail=f"Statut invalide : {payload.statut}")

    numero = payload.numero_bl or _ref_bl()
    existe = db.query(BLMarchandise).filter(
        BLMarchandise.numero_bl == numero).first()
    if existe:
        raise HTTPException(status_code=409, detail=f"Numero de B/L deja utilise : {numero}")

    b = BLMarchandise(
        numero_bl=numero,
        navire_id=payload.navire_id,
        escale_id=payload.escale_id,
        client_id=payload.client_id,
        article_id=payload.article_id,
        designation_marchandise=payload.designation_marchandise,
        quantite=payload.quantite,
        unite=payload.unite or "sacs",
        conditionnement=payload.conditionnement,
        poids_total_kg=payload.poids_total_kg,
        volume_m3=payload.volume_m3,
        nombre_colis=payload.nombre_colis,
        statut=payload.statut,
        date_emission=payload.date_emission or date.today(),
        notes=payload.notes,
        cree_par=current_user.id,
    )
    db.add(b)
    db.commit()
    db.refresh(b)
    return {"success": True, "data": _to_dict(b)}


@router.get("/bl-marchandises")
def lister_bls(
    _perm: User = Depends(require_perm("acconage.connaissement.read")),
    navire_id: Optional[int] = Query(None),
    client_id: Optional[int] = Query(None),
    article_id: Optional[int] = Query(None),
    code_article: Optional[str] = Query(None),
    statut: Optional[str] = Query(None),
    db: Session = Depends(get_db),
):
    """Liste les B/L par marchandise - filtrable par navire, client,
    article (code) et statut."""
    q = db.query(BLMarchandise)
    if navire_id is not None:
        q = q.filter(BLMarchandise.navire_id == navire_id)
    if client_id is not None:
        q = q.filter(BLMarchandise.client_id == client_id)
    if article_id is not None:
        q = q.filter(BLMarchandise.article_id == article_id)
    if code_article:
        q = q.join(Article, BLMarchandise.article_id == Article.id).filter(
            Article.code.ilike(f"%{code_article}%"))
    if statut:
        q = q.filter(BLMarchandise.statut == statut)
    rows = q.order_by(BLMarchandise.created_at.desc()).all()
    return {"success": True, "data": [_to_dict(b) for b in rows], "total": len(rows)}


@router.get("/bl-marchandises/{bl_id}")
def detail_bl(bl_id: int, db: Session = Depends(get_db),
              _perm: User = Depends(require_perm("acconage.connaissement.read"))):
    b = db.query(BLMarchandise).filter(BLMarchandise.id == bl_id).first()
    if not b:
        raise HTTPException(status_code=404, detail="B/L introuvable")
    return {"success": True, "data": _to_dict(b)}


@router.put("/bl-marchandises/{bl_id}")
def modifier_bl(bl_id: int, payload: BLMarchandiseUpdate,
                db: Session = Depends(get_db),
                _perm: User = Depends(require_perm("acconage.connaissement.modify"))):
    b = db.query(BLMarchandise).filter(BLMarchandise.id == bl_id).first()
    if not b:
        raise HTTPException(status_code=404, detail="B/L introuvable")
    data = payload.model_dump(exclude_unset=True)
    if "statut" in data:
        if data["statut"] not in STATUTS_BL:
            raise HTTPException(status_code=400, detail=f"Statut invalide : {data['statut']}")
    for k, v in data.items():
        setattr(b, k, v)
    db.commit()
    db.refresh(b)
    return {"success": True, "data": _to_dict(b)}


@router.delete("/bl-marchandises/{bl_id}", status_code=204)
def supprimer_bl(bl_id: int, db: Session = Depends(get_db),
                  _perm: User = Depends(require_perm("acconage.connaissement.delete"))):
    b = db.query(BLMarchandise).filter(BLMarchandise.id == bl_id).first()
    if not b:
        raise HTTPException(status_code=404, detail="B/L introuvable")
    if b.statut == "livre":
        raise HTTPException(status_code=400, detail="Un B/L livre ne peut pas etre supprime")
    db.delete(b)
    db.commit()
