# Guide de Déploiement Production & Local  EVO-LOG SaaS

Ce document contient la procédure officielle de déploiement pour les environnements de **Développement Local**, de **Production Railway (Backend FastAPI)** et de **Production Vercel (Frontend Next.js PWA)**.

---

## 🐋 1. Déploiement Docker Compose

Compose démarre PostgreSQL et Redis sur un réseau interne sans port hôte.
Les ports frontend/backend ne sont liés qu'à l'interface locale : en production,
placez un reverse proxy TLS sur l'hôte et faites-le pointer vers ces ports.
Ne publiez jamais directement PostgreSQL ou Redis sur Internet.

Préparez les secrets et les URL accessibles par le navigateur :

```bash
cp docker.env.example .env
openssl rand -hex 32
```

Générez une valeur distincte pour `POSTGRES_PASSWORD`, `REDIS_PASSWORD`,
`SECRET_KEY` et `NEXTAUTH_SECRET`, puis renseignez-les dans `.env`.
`NEXTAUTH_URL` doit être l'URL publique du frontend et `NEXT_PUBLIC_API_URL`
l'URL publique HTTPS du backend (en local : `http://localhost:3000` et
`http://localhost:8000`). N'utilisez pas `http://backend:8000` dans
`NEXT_PUBLIC_API_URL` : ce nom DNS n'est résolu que dans le réseau Docker,
pas par le navigateur. `BACKEND_CORS_ORIGINS` doit être une liste JSON
contenant l'origine exacte du frontend, par exemple
`'["https://app.example.cm"]'` en production.
L'exemple `.env` démarre en `ENVIRONMENT=development` pour le poste local.
Avant un déploiement, passez explicitement à `ENVIRONMENT=production` et
retirez toute origine `localhost` de `BACKEND_CORS_ORIGINS` : le backend
refuse volontairement les origines locales en production.

```bash
docker compose up -d --build
```

Le frontend s'exécute en mode production ; les images ne sont pas remplacées
par des sources locales montées en volume. PostgreSQL/Redis restent accessibles
aux services internes uniquement.

---

## 🚂 2. Déploiement Backend sur Railway (FastAPI + PostgreSQL + Redis)

Le backend FastAPI est déployé sur **Railway** depuis son conteneur Docker.

### Démarrage Railway

Railway utilise [`evo-log-backend/railway.json`](../evo-log-backend/railway.json),
qui lance `./docker-entrypoint.sh` depuis l'image construite par
[`evo-log-backend/Dockerfile`](../evo-log-backend/Dockerfile). L'entrypoint
attend PostgreSQL, applique les migrations Alembic de façon sérialisée, lance
une réparation bornée des colonnes utilisateur, puis démarre Uvicorn.
Il ne lance ni seeder `SEED_DATA` ni worker Celery ; un worker requis doit être
déployé comme service séparé.

### Variables d'Environnement Recommandées sur Railway :

| Variable | Valeur Explication / Exemple |
| --- | --- |
| `DATABASE_URL` | Fourni automatiquement par le plugin PostgreSQL Railway |
| `REDIS_URL` | Fourni automatiquement par le plugin Redis Railway |
| `SECRET_KEY` | Secret unique aléatoire d'au moins 32 caractères (ex. `openssl rand -hex 32`) |
| `BACKEND_CORS_ORIGINS` | Tableau JSON des origines autorisées, par ex. `["https://EVO-LOG-frontend.vercel.app"]` |
| `ENVIRONMENT` | `production` |
| `SETUP_TOKEN` | Optionnel ; secret nécessaire uniquement si les endpoints de setup doivent être utilisés |
| `SETUP_SUPERADMIN_PASSWORD`, `SETUP_ADMIN_PASSWORD` | Optionnels ; configurez-les uniquement si vous voulez imposer explicitement ces mots de passe initiaux |

---

## 📐 3. Déploiement Frontend sur Vercel (Next.js 14 PWA)

Le frontend Next.js 14 est déployé sur **Vercel**.

### Procédure de déploiement :
1. Connecter le dépôt `ERP-logistique-` sur Vercel.
2. Définir le **Root Directory** sur `EVO-LOG-frontend`.
3. Configurer les variables d'environnement suivantes :

| Variable | Valeur Exemple |
| --- | --- |
| `NEXT_PUBLIC_API_URL` | `https://EVO-LOG-backend.up.railway.app` |
| `NEXTAUTH_URL` | `https://EVO-LOG-frontend.vercel.app` |
| `NEXTAUTH_SECRET` | Secret aléatoire distinct de `SECRET_KEY` backend |

4. Exécuter le build Vercel (`npm run build`).

---

## ✅ 4. Procédure de Vérification Post-Déploiement

1. **Vérifier le Healthcheck Backend** :
   ```bash
   curl -i https://EVO-LOG-backend.up.railway.app/api/health
   # Réponse attendue : {"status":"ok","service":"EVO-LOG SaaS","version":"1.0.0"}
   ```
2. **Tester la Connexion d'un Compte Seeder** :
   - Utiliser le compte administrateur provisionné par la procédure de déploiement, sans identifiant par défaut partagé.
   - Vérifier que la Sidebar affiche les menus autorisés et grise les modules non attribués avec le cadenas 🔒.
