"""Generateur generique de donnees de test pour EVO-LOG.

Remplit les tables metier vides (celles qui ont une colonne company_id)
avec N lignes coherentes : valeurs par heuristique de nom/type,
cles etrangeres resolues vers des lignes reelles du parent
(meme company_id de prefere), company_id toujours renseigne.

Idempotent : les tables non vides sont sautees. Les tables sans
company_id (referentiels partages) ne sont jamais touchees.

Usage :
    python scripts/seed_generic_data.py [--rows 3] [--db chemin.db]
"""
import argparse
import random
import sqlite3
import sys
from datetime import date, datetime, timedelta

random.seed(42)

TYPE_INT = ("INT", "INTEGER", "BIGINT", "SMALLINT")
TYPE_REAL = ("REAL", "FLOAT", "DOUBLE", "NUMERIC", "DECIMAL")
TYPE_DATE = ("DATE",)
TYPE_DT = ("DATETIME", "TIMESTAMP")
SKIP_COLS = {"id", "created_at", "updated_at"}


def col_type(t):
    t = (t or "").upper()
    if any(k in t for k in TYPE_INT):
        return "int"
    if any(k in t for k in TYPE_REAL):
        return "real"
    if "DATE" in t and "TIME" not in t:
        return "date"
    if any(k in t for k in TYPE_DT):
        return "dt"
    return "text"


def gen_value(col, ctype, ctx, seq):
    name = col["name"].lower()
    n = seq
    # FK d'abord : resoudre vers une ligne reelle du parent
    fks = ctx["fks"].get(col["name"])
    if fks:
        parent, pcol = fks
        pid = ctx["parent_ids"].get((parent, pcol))
        if pid:
            return pid[n % len(pid)]
        return None  # parent vide -> NULL si possible
    if name == "company_id":
        return ctx["company_id"]
    if name in SKIP_COLS:
        return None
    if ctype == "int":
        if name.endswith("_id") or name == "id":
            return n + 1
        if name.startswith(("is_", "has_", "actif")):
            return 1
        if "annee" in name or "year" in name:
            return 2025
        if "mois" in name or "month" in name:
            return (n % 12) + 1
        if "jour" in name or "day" in name or "nombre" in name or "quantite" in name:
            return (n % 20) + 1
        if "note" in name or "score" in name or "taux" in name or "pourcent" in name:
            return round(random.uniform(50, 98), 2) if "taux" in name or "pourcent" in name else n + 10
        return (n + 1) * 1000
    if ctype == "real":
        if "latitude" in name or "lat" == name[-3:]:
            return round(random.uniform(2.0, 12.0), 6)
        if "longitude" in name or "lng" in name or "lon" in name:
            return round(random.uniform(8.0, 16.0), 6)
        if any(k in name for k in ("montant", "prix", "salaire", "total", "cout", "tarif", "solde", "ht", "ttc", "tva", "net", "brut")):
            return round(random.uniform(50000, 5000000), 2)
        if "taux" in name or "taux_" in name or "tva" in name or "remise" in name or "penalite" in name:
            return round(random.uniform(0, 25), 2)
        return round(random.uniform(1, 1000), 2)
    if ctype == "date":
        d = date(2025, 1, 1) + timedelta(days=random.randint(0, 300))
        return d.isoformat()
    if ctype == "dt":
        d = datetime(2025, 1, 1) + timedelta(days=random.randint(0, 300),
                                            hours=random.randint(0, 23),
                                            minutes=random.randint(0, 59))
        return d.isoformat(sep=" ", timespec="seconds")
    # texte
    if "email" in name:
        return f"test{n}@evo-log.cm"
    if any(k in name for k in ("telephone", "phone", "mobile", "fax")):
        return f"+2376{random.randint(10000000, 99999999)}"
    if "url" in name or "site" in name or "lien" in name:
        return "https://example.com"
    if "nom" in name or "name" in name or "designation" in name or "libelle" in name \
            or "titre" in name or "objet" in name or "sujet" in name or "intitule" in name:
        return f"Test {col['name'].replace('_', ' ').title()} {n + 1}"
    if any(k in name for k in ("numero", "reference", "code", "ref_")):
        pref = "".join(w[0] for w in name.split("_") if w)[:6].upper() or "REF"
        return f"{pref}-{2025}-{1000 + n}-{random.randint(100, 9999)}"
    if "statut" in name or "status" in name or "etat" in name or "state" in name:
        return "actif"
    if "description" in name or "commentaire" in name or "notes" in name or "corps" in name or "message" in name:
        return f"Donnee de test {n + 1}"
    if name.endswith("_json") or name in ("features", "modules_inclus", "donnees", "metadata"):
        return "[]"
    if "adresse" in name or "address" in name:
        return "Douala, Cameroun"
    if "ville" in name or "city" in name:
        return "Douala"
    if "pays" in name or "country" in name:
        return "Cameroun"
    if "devise" in name or "currency" in name:
        return "XAF"
    if "type_" in name or name.startswith("type"):
        return "standard"
    if name.endswith("_id"):
        return n + 1
    if "date" in name:
        return date(2025, 6, 1).isoformat()
    return f"valeur_test_{n + 1}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rows", type=int, default=3)
    ap.add_argument("--db", default="evo_log_erp.db")
    ap.add_argument("--until-stable", action="store_true", help="boucle jusqu'a plus de progression")
    ap.add_argument("--company", type=int, default=None,
                    help="company_id cible (defaut: toutes les companies)")
    ap.add_argument("--shared", action="store_true",
                    help="inclure les tables sans company_id (referentiels/metier partage)")
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    con.row_factory = sqlite3.Row
    cur = con.cursor()

    tables = [r[0] for r in cur.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]

    companies = [r["id"] for r in cur.execute("SELECT id FROM companies")] or [None]
    targets = [args.company] if args.company else companies

    filled, skipped, errors = [], 0, []
    reasons = {}
    max_passes = 10 if args.until_stable else 1
    for _pass in range(max_passes):
        pass_filled = 0
        for table in tables:
            cols_info = list(cur.execute(f'PRAGMA table_info("{table}")'))
            colnames = {c[1] for c in cols_info}
            is_shared = "company_id" not in colnames
            if is_shared and not args.shared:
                skipped += 1
                reasons["SANS_COMPANY_ID"] = reasons.get("SANS_COMPANY_ID",0)+1
                continue  # referentiels partages : jamais touches
            # deja des lignes -> skip (idempotent)
            try:
                if cur.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0] > 0:
                    skipped += 1
                    reasons["DEJA_PEUPLE"] = reasons.get("DEJA_PEUPLE",0)+1
                    continue
            except Exception:
                skipped += 1
                reasons["ERREUR_SQL"] = reasons.get("ERREUR_SQL",0)+1
                continue

            # FK map: col -> (parent_table, parent_pk)
            fks = {}
            try:
                for fk in cur.execute(f'PRAGMA foreign_key_list("{table}")'):
                    # fk: id, seq, table, from, to, ...
                    fks.setdefault(fk[3], (fk[2], fk[4] or "id"))
            except Exception:
                pass

            notnull = {c[1]: c for c in cols_info
                       if c[3] == 1 and c[4] is None and c[1] not in SKIP_COLS}
            allcols = [c[1] for c in cols_info if c[1] not in SKIP_COLS]

            # colonnes couvertes par un index UNIQUE : suffixer pour eviter
            # les collisions entre lignes/companies
            unique_cols = set()
            company_only_unique = False
            try:
                for idx in cur.execute(f'PRAGMA index_list("{table}")'):
                    if idx[2]:  # index unique
                        ucols = [r[2] for r in cur.execute(
                            f'PRAGMA index_info("{idx[1]}")')]
                        if ucols == ["company_id"]:
                            company_only_unique = True
                        unique_cols.update(c for c in ucols if c not in SKIP_COLS)
            except Exception:
                pass

            # cache des ids parents par company
            parent_cache = {}

            def parent_ids(parent, pcol, comp):
                key = (parent, pcol, comp)
                if key in parent_cache:
                    return parent_cache[key]
                ids = []
                try:
                    q = f'SELECT "{pcol}" FROM "{parent}"'
                    if comp is not None:
                        pcols = {c[1] for c in cur.execute(f'PRAGMA table_info("{parent}")')}
                        if "company_id" in pcols:
                            ids = [r[0] for r in cur.execute(
                                q + " WHERE company_id=? LIMIT 10", (comp,))]
                    if not ids:
                        ids = [r[0] for r in cur.execute(q + " LIMIT 10")]
                except Exception:
                    pass
                parent_cache[key] = ids
                return ids

            inserted = 0
            nrows = 1 if company_only_unique else args.rows
            table_targets = [None] if is_shared else targets
            for comp in table_targets:
                for n in range(nrows):
                    row = {}
                    ok = True
                    ctx = {"fks": fks, "company_id": comp,
                           "parent_ids": {}}
                    # pre-charger les parents pour ce comp
                    for col in allcols:
                        if col in fks:
                            parent, pcol = fks[col]
                            ctx["parent_ids"][(parent, pcol)] = parent_ids(parent, pcol, comp)
                    for col in allcols:
                        info = next(c for c in cols_info if c[1] == col)
                        ctype = col_type(info[2])
                        v = gen_value(info, ctype, ctx, n)
                        if col in unique_cols and isinstance(v, str):
                            v = f"{v}#{comp}-{n}"
                        if col in notnull and v is None:
                            ok = False
                            break
                        row[col] = v
                    if not ok:
                        reasons["NOT_NULL_NON_RENSEIGNE"] = reasons.get("NOT_NULL_NON_RENSEIGNE",0)+1
                        continue
                    try:
                        ph = ",".join("?" for _ in row)
                        cur.execute(
                            f'INSERT INTO "{table}" ({",".join(row.keys())}) VALUES ({ph})',
                            list(row.values()))
                        inserted += 1
                    except Exception as e:
                        errors.append(f"{table}: {e}")
                        reasons["INSERT_ECHOUE"] = reasons.get("INSERT_ECHOUE",0)+1
                        break
            if inserted:
                filled.append((table, inserted))
                pass_filled += 1
        con.commit()
        if pass_filled == 0:
            break
    if args.until_stable:
        print(f"(passes jusqu'a stabilite, max {max_passes})")
    print(f"Tables remplies : {len(filled)}")
    for t, n in filled[:40]:
        print(f"  {n:3d} {t}")
    if len(filled) > 40:
        print(f"  ... +{len(filled)-40} autres")
    print(f"Tables sautees : {skipped}")
    if reasons:
        print("Reasons de skip :")
        for k,v in sorted(reasons.items(),key=lambda x:-x[1]):
            print(f"  {v:5d} {k}")
    print(f"Erreurs : {len(errors)}")
    for e in errors[:10]:
        print("  !", e)
    con.close()


if __name__ == "__main__":
    main()
