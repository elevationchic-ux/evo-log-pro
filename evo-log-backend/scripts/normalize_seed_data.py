"""Normalise les donnees generees par seed_generic_data.py :
- colonnes ENUM : remplace les valeurs invalides par la 1re valeur valide
- colonnes Date pures : tronque 'YYYY-MM-DD HH:MM:SS' -> 'YYYY-MM-DD'

Le generateur sqlite-brut ne connait ni les enums ORM ni les types Date ;
ce script repare a posteriori via Base.metadata. Idempotent.

Usage : python scripts/normalize_seed_data.py [--db chemin.db]
"""
import argparse
import sqlite3
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import app.main  # noqa: F401 — enregistre tous les modeles
from app.core.database import Base
from sqlalchemy import Date, DateTime, Enum


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default="evo_log_erp.db")
    args = ap.parse_args()

    con = sqlite3.connect(args.db)
    cur = con.cursor()
    enum_fixed = date_fixed = 0

    for table in Base.metadata.tables.values():
        tname = table.name
        for col in table.columns:
            try:
                if isinstance(col.type, Enum) and col.type.enums:
                    valid = list(col.type.enums)
                    marks = ",".join("?" for _ in valid)
                    n = cur.execute(
                        f'SELECT COUNT(*) FROM "{tname}" WHERE "{col.name}" IS NOT NULL '
                        f'AND "{col.name}" NOT IN ({marks})',
                        valid).fetchone()[0]
                    if n:
                        cur.execute(
                            f'UPDATE "{tname}" SET "{col.name}"=? WHERE "{col.name}" IS NOT NULL '
                            f'AND "{col.name}" NOT IN ({marks})',
                            [valid[0]] + valid)
                        enum_fixed += n
                        print(f"  enum {tname}.{col.name}: {n} -> {valid[0]}")
                elif isinstance(col.type, Date) and not isinstance(col.type, DateTime):
                    n = cur.execute(
                        f'UPDATE "{tname}" SET "{col.name}"=substr("{col.name}",1,10) '
                        f'WHERE "{col.name}" LIKE ? AND instr("{col.name}",\' \')>0',
                        ("____-__-__%",)).rowcount
                    if n:
                        date_fixed += n
                        print(f"  date {tname}.{col.name}: {n}")
            except Exception:
                continue

    con.commit()
    print(f"Normalisation : {enum_fixed} enums corriges, {date_fixed} dates corrigees")
    con.close()


if __name__ == "__main__":
    main()
