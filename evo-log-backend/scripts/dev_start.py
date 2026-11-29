"""Lanceur de dev EVO-LOG : propose les donnees de test puis demarre
backend (uvicorn :8000) et frontend (next dev :3000).

Usage : python scripts/dev_start.py [--no-seed] [--backend-only] [--frontend-only]
"""
import os
import subprocess
import sys

BACKEND_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FRONTEND_DIR = os.path.join(os.path.dirname(BACKEND_DIR), "evo-log-frontend")
VENV_PY = os.path.join(BACKEND_DIR, ".venv", "Scripts", "python.exe")
PY = VENV_PY if os.path.exists(VENV_PY) else sys.executable


def ask_seed() -> bool:
    if "--no-seed" in sys.argv:
        return False
    try:
        rep = input("Lancer avec les donnees de test (2 entreprises, tous les profils RBAC) ? [O/n] ").strip().lower()
    except EOFError:
        return False
    return rep in ("", "o", "oui", "y", "yes")


def run_seed() -> bool:
    print("-> Seed des donnees de test (peut prendre quelques minutes)...")
    r = subprocess.run([PY, os.path.join(BACKEND_DIR, "scripts", "seed_data.py")], cwd=BACKEND_DIR)
    if r.returncode != 0:
        print("!! Seed en echec — demarrage sans reseed.")
        return False
    print("-> Seed OK")
    return True


def main() -> int:
    seed = ask_seed()
    if seed:
        run_seed()
    else:
        print("-> Demarrage SANS donnees de test : base remise a zero (schema vide).")
        for suffix in ("", "-wal", "-shm"):
            f = os.path.join(BACKEND_DIR, "evo_log_erp.db" + suffix)
            try:
                if os.path.exists(f):
                    os.remove(f)
            except OSError as e:
                print(f"   ! impossible de supprimer {f}: {e} (fermer le backend)")

    procs = []
    if "--frontend-only" not in sys.argv:
        print("-> Backend uvicorn sur http://localhost:8000 ...")
        procs.append(subprocess.Popen(
            [PY, "-m", "uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"],
            cwd=BACKEND_DIR))
    if "--backend-only" not in sys.argv:
        npm = "npm.cmd" if os.name == "nt" else "npm"
        print("-> Frontend next dev sur http://localhost:3000 ...")
        env = dict(os.environ, NEXT_PUBLIC_API_URL="http://localhost:8000")
        procs.append(subprocess.Popen([npm, "run", "dev"], cwd=FRONTEND_DIR, env=env))

    print("\nCtrl+C pour tout arreter.\n")
    try:
        for p in procs:
            p.wait()
    except KeyboardInterrupt:
        for p in procs:
            p.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())
