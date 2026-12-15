"""Paramètres fiscaux configurables - barèmes CEMAC/Cameroun.

Chaque clé a une VALEUR PAR DÉFAUT officielle (sources CNPS.cm, CLEISS,
MINFI, tarif CEMAC) et peut être surchargée par tenant via la table
``parametres_fiscaux``. Les services de calcul lisent toujours via
``get()`` : une valeur en base prime, sinon le défaut officiel.

Clés exposées :
  CNPS   : cnps_pension_taux, cnps_pf_taux, cnps_at_taux,
           plafond_cnps_mensuel
  IRPP   : irpp_abattement_annuel, irpp_tranches (JSON)
  TVA    : tva_taux, tva_centimes_additionnels
  Douane : redevance_informatique_taux, cci_taux, prelevement_ohada_taux,
           precompte_is_taux
  IS     : is_taux
"""
import json
from typing import Any, Optional

from sqlalchemy.orm import Session

from app.models.parametre_fiscal import ParametreFiscal

# ─── Défauts officiels (à re-vérifier à chaque loi de finances) ──────────
DEFAUTS: dict[str, dict[str, Any]] = {
    "cnps_pension_taux": {"valeur": 0.042, "libelle": "CNPS pension (part salariale = patronale)", "unite": "fraction"},
    "cnps_pf_taux": {"valeur": 0.07, "libelle": "CNPS prestations familiales (patronal)", "unite": "fraction"},
    "cnps_at_taux": {"valeur": 0.0175, "libelle": "CNPS accidents du travail (patronal, risque faible)", "unite": "fraction"},
    "plafond_cnps_mensuel": {"valeur": 750000.0, "libelle": "Plafond mensuel CNPS (pension + PF)", "unite": "XAF/mois"},
    "taxe_apprentissage_taux": {"valeur": 0.0025, "libelle": "Taxe d'apprentissage (estimée, à valider)", "unite": "fraction"},
    "fonds_promotion_taux": {"valeur": 0.001, "libelle": "Fonds de promotion des compétences (estimé, à valider)", "unite": "fraction"},
    "irpp_abattement_annuel": {"valeur": 500000.0, "libelle": "Abattement forfaitaire annuel IRPP", "unite": "XAF/an"},
    "irpp_tranches": {
        "valeur": [
            {"jusqua": 2000000, "taux": 0.10},
            {"jusqua": 3000000, "taux": 0.15},
            {"jusqua": 5000000, "taux": 0.25},
            {"jusqua": None, "taux": 0.35},
        ],
        "libelle": "Barème IRPP annuel (tranches sur revenu net après abattement)",
        "unite": "JSON",
    },
    "tva_taux": {"valeur": 0.1925, "libelle": "TVA normale", "unite": "fraction"},
    "tva_centimes_additionnels": {"valeur": 0.10, "libelle": "Centimes additionnels sur TVA", "unite": "fraction"},
    "redevance_informatique_taux": {"valeur": 0.0045, "libelle": "Redevance informatique douanière", "unite": "fraction"},
    "cci_taux": {"valeur": 0.01, "libelle": "Contribution Communautaire d'Intégration", "unite": "fraction"},
    "prelevement_ohada_taux": {"valeur": 0.0005, "libelle": "Prélèvement communautaire OHADA", "unite": "fraction"},
    "precompte_is_taux": {"valeur": 0.022, "libelle": "Précompte IS importateur", "unite": "fraction"},
    "is_taux": {"valeur": 0.30, "libelle": "Impôt sur les Sociétés", "unite": "fraction"},
}


def _decode(raw: str) -> Any:
    try:
        return json.loads(raw)
    except (json.JSONDecodeError, TypeError):
        return raw


def get(db: Session, cle: str, company_id: Optional[int] = None, defaut: Any = None) -> Any:
    """Valeur effective d'un paramètre : tenant > global > défaut officiel."""
    if cle not in DEFAUTS:
        raise KeyError(f"Paramètre fiscal inconnu : {cle}")
    q = db.query(ParametreFiscal).filter(ParametreFiscal.cle == cle)
    if company_id is not None:
        row = q.filter(ParametreFiscal.company_id == company_id).first()
        if row is not None:
            return _decode(row.valeur)
    row = q.filter(ParametreFiscal.company_id.is_(None)).first()
    if row is not None:
        return _decode(row.valeur)
    return DEFAUTS[cle]["valeur"] if defaut is None else defaut


def liste(db: Session, company_id: Optional[int] = None) -> list[dict]:
    """Tous les paramètres avec leur valeur effective pour le tenant."""
    out = []
    for cle, meta in DEFAUTS.items():
        surcharge = None
        if company_id is not None:
            row = db.query(ParametreFiscal).filter(
                ParametreFiscal.cle == cle,
                ParametreFiscal.company_id == company_id,
            ).first()
            if row is not None:
                surcharge = row
        globale = db.query(ParametreFiscal).filter(
            ParametreFiscal.cle == cle,
            ParametreFiscal.company_id.is_(None),
        ).first()
        effective = _decode((surcharge or globale).valeur) if (surcharge or globale) else meta["valeur"]
        out.append({
            "cle": cle,
            "valeur": effective,
            "valeur_defaut": meta["valeur"],
            "personnalise": (surcharge or globale) is not None,
            "portee": "tenant" if surcharge else ("global" if globale else "defaut"),
            "libelle": meta["libelle"],
            "unite": meta.get("unite"),
            "description": (surcharge or globale).description if (surcharge or globale) else None,
        })
    return out


def set_valeur(
    db: Session,
    cle: str,
    valeur: Any,
    company_id: Optional[int],
    user: str,
    libelle: Optional[str] = None,
    description: Optional[str] = None,
) -> ParametreFiscal:
    """Crée ou met à jour la surcharge d'un paramètre (tenant ou global)."""
    if cle not in DEFAUTS:
        raise KeyError(f"Paramètre fiscal inconnu : {cle}")
    row = db.query(ParametreFiscal).filter(
        ParametreFiscal.cle == cle,
        ParametreFiscal.company_id == company_id,
    ).first()
    if row is None:
        row = ParametreFiscal(cle=cle, company_id=company_id)
        db.add(row)
    row.valeur = json.dumps(valeur, ensure_ascii=False)
    if libelle is not None:
        row.libelle = libelle
    if description is not None:
        row.description = description
    row.mis_a_jour_par = user
    db.commit()
    db.refresh(row)
    return row


def reinitialiser(db: Session, cle: str, company_id: Optional[int]) -> bool:
    """Supprime la surcharge : retour au défaut officiel."""
    row = db.query(ParametreFiscal).filter(
        ParametreFiscal.cle == cle,
        ParametreFiscal.company_id == company_id,
    ).first()
    if row is None:
        return False
    db.delete(row)
    db.commit()
    return True
