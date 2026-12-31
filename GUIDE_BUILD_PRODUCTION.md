# GUIDE BUILD PRODUCTION - EVO-LOG SaaS

## 📋 Prérequis Système

### Backend (Python/FastAPI)
- Python 3.9+
- pip ou poetry
- PostgreSQL 12+ (ou SQLite pour dev)
- Redis (optionnel, pour cache/Celery)

### Frontend (Next.js/React)
- Node.js 22+
- npm ou yarn
- TypeScript 5+

---

## 🔧 Build Backend

### 1. Installation Dépendances
```bash
cd evo-log-backend
pip install -r requirements.txt
```

### 2. Configuration Environment
```bash
# Copier fichier .env.example vers .env
cp .env.example .env

# Renseigner les URLs réelles de services et origines publiques.
# Générer SECRET_KEY avec : openssl rand -hex 32
```

### 3. Exécuter Migrations
```bash
# Créer toutes les migrations
alembic upgrade head
```

### 4. Seed Données (Optionnel)
```bash
python scripts/seed_data.py
```

### 5. Vérification Syntaxe
```bash
python -m py_compile app/main.py
python -m py_compile app/models/*.py
python -m py_compile app/services/*.py
```

### 6. Tests Unitaires
```bash
pytest tests/ -v
```

### 7. Build Production (Optionnel pour Docker)
```bash
# Si vous utilisez gunicorn
pip install gunicorn uvicorn
```

### 8. Démarrage Production
```bash
# Avec uvicorn
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 4

# Avec gunicorn (recommandé production)
gunicorn app.main:app -w 4 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

---

## 🎨 Build Frontend

### 1. Installation Dépendances
```bash
cd evo-log-frontend
npm install
```

### 2. Configuration Environment
```bash
# Créer fichier .env.local
NEXT_PUBLIC_API_URL=https://votre-api-domain.com
NEXTAUTH_SECRET=votre_secret_nextauth
```

### 3. Vérification TypeScript
```bash
npm run lint
```

### 4. Build Production
```bash
npm run build
```

### 5. Vérification Build
- Le build doit générer le dossier `.next`
- Vérifier qu'il n'y a pas d'erreurs TypeScript
- Vérifier qu'il y a 153+ pages générées

### 6. Start Production
```bash
npm start
```

---

## 🐳 Docker Build (Recommandé)

### Dockerfiles maintenus

Utilisez directement [`evo-log-backend/Dockerfile`](./evo-log-backend/Dockerfile)
et [`evo-log-frontend/Dockerfile`](./evo-log-frontend/Dockerfile). Les migrations
du backend s'exécutent au démarrage du conteneur, jamais pendant le build de
l'image. Le frontend utilise Node.js 22 et une image runtime séparée.

### Docker Compose

Le seul fichier Compose maintenu est [`docker-compose.yml`](./docker-compose.yml).
Ne réutilisez pas les anciens extraits Compose qui publiaient la base/Redis,
contenaient des mots de passe fixes ou donnaient au navigateur un nom DNS
interne Docker.

Copiez [`docker.env.example`](./docker.env.example) vers `.env`, générez des
secrets distincts (`openssl rand -hex 32`) et renseignez toutes les valeurs
obligatoires. Pour la production, utilisez `ENVIRONMENT=production`, des URL
HTTPS publiques et une origine CORS exacte sans `localhost`.

### Build et Run Docker
```bash
docker compose up -d --build
```

---

## ✅ Checklist Production

### Backend
- [ ] Python 3.9+ installé
- [ ] Dépendances installées (requirements.txt)
- [ ] .env configuré avec valeurs production
- [ ] PostgreSQL configuré et accessible
- [ ] Migrations exécutées (alembic upgrade head)
- [ ] Données seedées (optionnel)
- [ ] Tests passent (pytest)
- [ ] API fonctionne sur port 8000
- [ ] Health check accessible: `GET /api/health`

### Frontend
- [ ] Node.js 22+ installé
- [ ] Dépendances installées (npm install)
- [ ] .env.local configuré
- [ ] TypeScript lint pass (npm run lint)
- [ ] Build réussi (npm run build)
- [ ] Build génère dossier .next
- [ ] App fonctionne sur port 3000
- [ ] Navigation fonctionne
- [ ] Pages Cameroun/CEMAC accessibles

### Infrastructure
- [ ] Domaine configuré
- [ ] SSL/TLS configuré (HTTPS)
- [ ] Firewall configuré
- [ ] Backup configuré
- [ ] Monitoring configuré (Sentry, Prometheus)
- [ ] Logs configurés

---

## 🚀 Déployment Railway (Optionnel)

### Backend Railway
```bash
# Créer service PostgreSQL sur Railway
# Créer service Redis sur Railway

# Deploy backend
railway up
```

### Frontend Vercel
```bash
# Connecter repo GitHub
# Configurer variables d'environnement
# Deploy automatique
```

---

## 🔍 Vérification Post-Deployment

### Backend
```bash
# Health check
curl https://votre-api.com/api/health

# OpenAPI docs
curl https://votre-api.com/api/docs
```

### Frontend
```bash
# Homepage
curl https://votre-domain.com

# Page Cameroun
curl https://votre-domain.com/integration-cameroun
```

---

## 📝 Variables Environment Production

### Backend (.env)
```
DATABASE_URL=postgresql://user:pass@host:5432/dbname
SECRET_KEY=
REDIS_URL=redis://host:6379/0
ENVIRONMENT=production
BACKEND_CORS_ORIGINS='["https://app.example.cm"]'
MINIO_ENABLED=false
MINIO_ENDPOINT=minio:9000
# Si MinIO est active, renseigner des identifiants non-default fournis par le gestionnaire de secrets.
```
Générer `SECRET_KEY` avec `openssl rand -hex 32`. Ne pas démarrer en production
tant que cette valeur et les autres secrets requis ne sont pas renseignés.

### Frontend (.env.local)
```
NEXT_PUBLIC_API_URL=https://votre-api.com
NEXTAUTH_URL=https://app.example.cm
NEXTAUTH_SECRET=
```
Générer `NEXTAUTH_SECRET` séparément avec `openssl rand -hex 32` ; ne pas
réutiliser la `SECRET_KEY` backend.

---

**Date:** 18 janvier 2026  
**Statut:** Guide de build ; exécution de staging et validation d'infrastructure encore requises
