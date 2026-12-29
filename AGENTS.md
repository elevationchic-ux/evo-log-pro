# EVO-LOG - Guide architecte

ERP logistique Cameroun/CEMAC. Backend FastAPI + frontend Next.js 14.
Doctrine : aucune donnée fictive, isolation tenant stricte, RBAC granulaire,
calculs depuis les données réelles - jamais de montants inventés.

## Commandes de vérification

Backend (`evo-log-backend/`, venv `.venv`) :
```bash
.venv/Scripts/python -m compileall -q app/
.venv/Scripts/python -c "import app.main"          # import check
.venv/Scripts/python -m alembic upgrade head       # migrations (SQLite OK)
.venv/Scripts/python -m pytest tests/unit -q       # suite unitaire
```

Frontend (`evo-log-frontend/`) :
```bash
npx tsc --noEmit && npx next lint && npx next build
```

Stack locale : backend `uvicorn app.main:app --host 0.0.0.0 --port 8000`
(SANS `--reload` : le rechargement WatchFiles se bloque pendant le
bootstrap ~1000 tables - redémarrer le process manuellement après une
modif backend), frontend `npm run dev` (:3000,
`NEXT_PUBLIC_API_URL=http://localhost:8000`).

## Domaines normatifs couverts (backend + tests)

| Domaine | Références | Livré |
|---|---|---|
| Comptabilité | SYSCOHADA, CEMAC | 5 états (bilan, CR, TAFIRE, TFT, SIG), notes annexes, immobilisations amortissables, liasse fiscale TVA+IS, export PDF/HTML |
| GMAO | ISO 55000, IEC 60812 | Planification préventive par compteurs réels (heures/km/cycles), lubrifications, OT, équipements, priorités par criticité |
| Juridique | Droit OHADA/CEMAC | Contrats (reconduction, préavis), contentieux, échéances |
| RH / Paie | CEMAC CNPS, IRGM | Bulletin, charges salariales/patronales, DIPE, récapitulatif annuel |
| Magasin | FEFO/FIFO | Valorisation, allocation FEFO, inventaires tournants, écarts→écriture 603/37x |
| Ponts | - | Actif GMAO→immobilisation, écarts inventaire→compta |

## Points d'attention architecte

- **Permissions** : tout nouveau endpoint exige un code présent dans
  `app/core/permission_catalog.py` (sinon 403 silencieux). Modules :
  `comptabilite.*`, `fiscalite.*`, `immobilisations.*`, `maintindustrielle.*`,
  `juridique.*`, `magasin.*`, `rh.*`.
- **Auth** : aucun endpoint métier ne doit être public. Les routeurs
  internes utilisent `APIRouter(dependencies=[Depends(get_current_user)])`
  ou `require_perm(...)` par endpoint ; seuls restent publics : `auth/*`
  (login/register/refresh/2fa/forgot), webhooks (mobile-money, WhatsApp),
  `public_api/contact`, `status`, `pending_modules` (stub `pending:true`),
  `onboarding/register`, healthchecks (`collaboration`, `iot`, `telematics`).
  Ne jamais ajouter d'endpoint sans dépendance auth - l'audit 2025 a
  fermé ~150 endpoints exposés (tiers, transit, parc, magasin_store,
  fiscalite_cameroun, acconage, rh_avance, audit, marketplace, fleet…).
  **Stub pending_modules** : les routes non implémentées répondent
  200/202 + JSON `pending:true` + en-tête `X-Pending-Module: true`
  (exposé en CORS) - un smoke test par code HTTP seul est insuffisant,
  vérifier l'en-tête ou le corps `pending` (bug réel vécu : le routeur
  escalades monté sur `/escalations` au lieu de `/escalades` était
  masqué par ce stub).
- **RBAC granulaire** : `require_perm("domaine.sous_module.action")` - le
  code DOIT exister dans `app/core/permission_catalog.py`
  (`iter_permission_rows()`), sinon 403 pour tout tenant seedé.
  **Dette résolue** : les 113 codes orphelins reports/dashboard/
  departments/communication ont été catalogués + grants (mig 122) ;
  les 60 codes `admin.*`/`superadmin.*` sont désormais catalogués dans le
  domaine `plateforme` (sous-modules admin/superadmin) et matérialisés en
  table `permissions` (mig 131) - aucun grant métier, réservés au bypass
  level 0/1 (admin plateforme). `admin.support_ticket.*` est un motif de
  grant wildcard (ROLE_GRANTS), pas un code requis.
  Routeurs déjà granularisés :
  acquisition, agences, audit, fiscalite_cameroun, rh_avance, maintenance(+_gmao_avance),
  acconage, frais_missions, marketplace, magasin_wms_avance, magasin_store.
- **Tenant** : modèles avec `company_id` ; l'isolation est appliquée par
  `tenant_enforcement` (fail-open hors contexte tenant - les services
  doivent filtrer explicitement quand nécessaire). Filtre strict
  `company_id = :cid` : une ligne NULL devient invisible pour les tenants
  → tout ajout de `company_id` exige un backfill (migrations 123/124 =
  pattern : jointure FK + fallback mono-entreprise). **État vérifié
  (2026-12)** : au niveau ORM (`Base.metadata`), seules 10 tables
  n'ont pas `company_id` - toutes légitimement globales :
  `companies`, `organizations`, `permissions`, `role_permissions`,
  `user_roles`, `subscription_plans` (cœur plateforme/RBAC) et
  `retenues_source_ohada` (barème OHADA). La dette historique des
  ~180 entités est résorbée (migrations 123/124 + suivantes).
  **Note** : `tiers`/`clients`/`fournisseurs`/`partenaires` sont scopés -
  `company_id` vit sur `tiers` et l'héritage jointé l'expose aux classes
  filles (vérifié via `mapper.columns`). La base SQLite contenait
  ~21 tables orphelines non mappées ORM (legacy : `tournees`,
  `lignes_factures`, `maintenance_preventive`, `incidents`…) - les 16
  sans modèle ont été droppées (migration 128) ; les 5 de
  `app/models/reglementaire.py` (`reglementations`,
  `alertes_reglementaires`, `documents_utilisateur`,
  `procedures_operationnelles`, `faqs`) sont conservées : couche
  service testée, non exposée en HTTP (pas de routeur dédié -
  import direct par les services).
- **Idempotence** : écritures comptables auto portent une clé unique
  (`AMORT-{id}-{periode}`, `INV-ECART-{id}`) ; rejouer = refus propre.
- **Escalades** : moteur générique `app/services/escalation_service.py`
  (policies par tenant/domaine, paliers rôle+délais cumulés, scan 15 min
  dans lifespan, `ESCALATION_SCAN_DISABLED=1` pour couper). API
  `/api/v1/escalades` + page `/escalades`. Alertes externes niveau ≥ 2
  via `ESCALATION_ALERT_WEBHOOK_URL` (POST JSON par escalade vers la
  passerelle SMS/WhatsApp de l'exploitant - vide = canal inactif, jamais
  de faux succès). Délégations : `app/services/delegation_service.py` +
  `/api/v1/delegations` - le suppléant hérite des droits granulaires du
  titulaire (`require_perm` repli), migration 132, page
  `/admin/delegations`. Agréments datés : `POST
  /api/v1/accreditations/agrement` ouvre des modules/sous-modules du
  catalogue (`module`, `module.sous_module` → codes jokers `.*`) pour une
  période bornée - expiration automatique via `Accreditation.est_valide()`,
  `octroye_par` trace l'octroi ; UI dans `/admin/accreditations` (type
  « agrément », sélecteur d'arbre catalogue).
- **Hors-ligne** : outbox IndexedDB `src/utils/offlineSync.ts` (FIFO,
  retry 3× backoff, rejeu auto au `online`) + service worker
  `public/sw.js` + indicateur header + page `/offline`. Types :
  carburant, e-POD, incident QHSE, panne, pointage. Le pointage RH
  (`/portail-employe?tab=pointage`) passe ses données en QUERY STRING -
  `queuePointage` embarque la query dans `endpoint` ; un refus HTTP
  (4xx/5xx avec réponse) n'est JAMAIS mis en file (pas de doublon),
  seule l'absence de réponse réseau déclenche la file.
- **Honnêteté** : un montant non calculable est signalé, jamais estimé ;
  les taux CNPS/IRGM sont des barèmes simplifiés à valider par expert.
- **Migrations** : `sa.func.now()` (pas `sa.text('now()')`), idempotentes,
  SQLite-rejouables.
- **PDF** : WeasyPrint requiert Pango/Cairo (prod Linux) ; repli HTML
  automatique en dev Windows.

## Audit de couverture (réel, pas déclaratif)

**Profonds (logique métier normative + tests)** : comptabilité OHADA,
GMAO, juridique, paie CEMAC, magasin/FEFO/inventaires.

**Profonds + testés** (40+ nouveaux tests, suite complète 987 verts) :
comptabilité OHADA (5 états + TFT/SIG + immo + liasse + export),
GMAO (planification compteurs + préventif parc), juridique, paie CEMAC,
magasin (FEFO + inventaires + écarts→compta), douane CEMAC
(`taxation_douaniere.py` = moteur unique : DD + redevance 0.45 % +
CCI 1 % + OHADA 0.05 % + TVA 19,25 % + IS 2,2 %), transit CEMAC,
acconage (surestarie, redevances port), QHSE (accidentologie TF/TG),
acquisition (notation offres), transport international (stats/rapport),
RH (congés/absentéisme/paie), finance (balance âgée, clôture),
fiscalité Cameroun (TVA/CNPS/IRPP/IS), conformité RGPD (rétention),
WMS (écarts/cross-dock), BSC/CNCC, reporting (notifications/documents/
ruptures), magasin douane.

**Profonds existants (services métier, tests partiels)** : finance
avancée (DSO, scoring client), documents, notifications, tiers, RBAC,
intégrations externes (SYDONIA+, APIES, BEAC - gabarits documentés).

**Surface → services métier livrés** (chaque module modèle possède
désormais un service `app/services/*_service.py` + tests unitaires
`tests/unit/*` - données réelles uniquement, verdicts honnêtes) :
cold chain, heavylift, aménagement portuaire, log3pl/SLA, port ops,
cycle conteneur, ferroviaire, aérien, fluvial, coursier, pipeline,
b2b, transit CEMAC, port Cameroun, B/C/D/E-séries (transport,
fluvial, ferroviaire, aérien, courier, ops portuaires, b2b, transit,
3pl, pipeline, QHSE, parc, chat, frais, RH, finance, admin, superadmin,
dashboard, reports, compta, magasin, organisation, prestataires,
annuaire, accréditation, commercial, employé, support, chauffeur,
déclarant, collaborateur, chef personnel, départements, capteurs
carburant, traçabilité, gap bridge, technicien, formation,
réglementaire, numérotation, magasinier, mission, rapports,
commercial D2 veille concurrentielle).

**Transport avancé** (`transport_avance.py` + `transport_avance_complete.py`) :
schemas/routeur/service réalignés sur les modèles réels (Tournée→`tours`,
Livraison→`clients`/`point_dechargement`, enums `MissionStatus`/`CamionStatus`,
`Conducteur.is_active`). `PositionGPS.kilmetrage_actuel` = coquille du modèle,
conservée partout. `AnalyticsTransportService.kpi_transport` calcule depuis
`KPIPerformance`/`Mission` (plus de valeurs codées en dur). Migration `117`
reconstruit `livraisons`, `missions_sous_traitant`, `pods`, `documents_pod`
(FK `client_id` était typée `Date`). UI : `/transport-avance/analytique`
(GET) + `/transport-avance/operations` (tous les POST/PUT + dispatch/POD).

**Supply chain** (`supply_chain_service.py` + routeur `/api/v1/supply-chain`,
permissions `supply_chain.pilotage.read` / `supply_chain.commandes.*`, mig 142) :
vue consolidée de la chaîne réelle — `GET /pipeline` (compteurs par statut sur
bons de commande, commandes fournisseur, réceptions, stocks, demandes CS,
missions, retours/litiges), `GET /kpis` (valeur stock, articles sans prix,
commandes en retard, délai moyen réception, taux de service — `null` si non
calculable), `GET /flux` (chronologie unifiée filtrable client/fournisseur) et
le CRUD des **commandes fournisseur manuelles** (`POST /commandes`,
`GET /commandes[/{id}]`, `POST /commandes/{id}/annuler`) — seul le
réapprovisionnement automatique existait. Prix : fourni ou repris de la fiche
stock ; une ligne sans aucun prix refuse la commande entière (pré-validation
avant toute écriture). UI : `/supply-chain`. Côté customer service :
`DemandeRetrait`/`DemandeTransport`/`Nantissement` (migrations 136-140,
`/api/v1/customer-service`) — retraits bloqués jusqu'à solvabilité réelle,
bon de livraison multi-signataires, transport tarifé par le CS puis
planifié en mission (`mission_id`, mig 141), nantissements gélant le silo à
l'exécution. Portail B2B : `/api/v1/b2b-portal/demandes-*` (canal
`portail_b2b`) + page `/portail-b2b/demandes`.

**Modules sans service métier (justifiés)** : `fix_tables.py`
(script utilitaire, pas un domaine), `rbac.py` (enums uniquement).

## Reste à couvrir (prochains chantiers)

- ~~Économie / analytique~~ : fait (`economie_service`, `rentabilite_service`,
  `rentabilite_mission_service` - recette fret vs couts par mission)
- ~~Paie cumuls~~ : fait (`paie_service` - cumuls annuels, méthode du taux
  cumulé IRGM sur barème source unique `rh_avance_service`, bulletin + PDF
  WeasyPrint avec repli)
- ~~Exposition API~~ : fait (`/api/v1/metier` - 57 endpoints
  (49 GET analytiques + 7 POST calculateurs + paramètres), permissions
  catalogue réel) + page frontend `/app/(app)/metier` couvrant tous les
  GET analytiques en 7 sections par domaine + `metierAPI` typé
- Endpoints en écriture : déjà couverts par les routeurs CRUD dédiés
  (`*_deep.py`, `new_k_modules.py`) - les services analytiques sont
  volontairement read-only
- ~~Registres deep sans écran~~ : fait - `src/lib/deep-crud.tsx` +
  `src/lib/deep-configs/*.ts` (générés depuis routers `*_deep` + schémas
  Create) → **61 pages `/<domaine>/donnees`** couvrant ~579 ressources
  CRUD (liste + création + **édition/suppression** via PUT/DELETE `/{id}`,
  pagination client 100/page, datalists de suggestion pour les FK
  `employe_id`/`client_id`/`fournisseur_id`/`user_id`/`tiers_id`) + index
  `/referentiels` + module nav « Pilotage & Registres » dans
  `navigationRegistry.ts`. Régénérer via `_analyse/gen_deep_pages.py`
- ~~Préfixes API sans UI~~ : fait - page `/app/(app)/outils` couvre les 6
  derniers préfixes (`privacy` RGPD, `e-invoicing`, `marketplace` clés API,
  `freight-exchange` offres, `digital-twin` yard-state, `gamification`
  driver-scores) + `deepAPI` ; entrée « Outils & conformité » dans le
  module nav Pilotage
- ~~Organigramme port autonome~~ : fait - `landingRouteFor`
  (`src/lib/auth.ts`) route **les 29 rôles métier** vers leur espace
  (DAF→finance, chefs de départements→dashboards domaine,
  opérationnels→portails/dashboards, JURISTE→/juridique,
  SECRETAIRE→/portail-employe, CHAUFFEUR→/chauffeur, CLIENT_B2B→
  /client-portal, GARDIEN/AGENT_ENTRETIEN→/portail-employe,
  SUPPORT_IT→/security/dashboard, MANUTENTIONNAIRE/OPERATEUR_CHARIOT→
  /port-operations/dashboard). Rôles `JURISTE`, `SECRETAIRE`, `CHAUFFEUR`
  (migration 115) + `GARDIEN`, `AGENT_ENTRETIEN`, `SUPPORT_IT`,
  `MANUTENTIONNAIRE`, `OPERATEUR_CHARIOT` (migration 116) ajoutés à
  `ROLE_GRANTS` - mécanisme additif/idempotent. Nav : mapping
  `port-operations`→modules `port`+`acconage` dans
  `NAV_TO_PERM_MODULE`, GARDIEN autorisé au module pour ses gate passes,
  rôles terrain ajoutés aux `requiredRoles` des sous-modules quai/gate.
  La nav reste filtrée par `modulesAllowed` + permissions granulaires.
- ~~IA prédictive sans UX~~ : fait - `/outils` onglet « IA prédictive »
  (forecast-demand, fuel-anomalies, client-risk-score) ; l'assistant
  conversationnel `/ai/assistant/chat` répond 501 → volontairement non
  exposé. Page `/transport-avance/analytique` : 13 endpoints GET
  paramétrés de `transport_avance.py` (coûts km, carburant, temps
  conduite, sous-traitants, accidents, maintenance, GPS, géofencing,
  conducteurs, KPIs) + entrée nav sous `transport-flotte`.
- ~~Changement d'agence~~ : fait - module Agences complet.
  `app/core/agency_context.py` + `agency_enforcement.py` (miroir
  `tenant_*` : contextvars + events ORM `do_orm_execute`/`before_flush`,
  fail-open hors contexte, `agency_id NULL` = donnée partagée visible
  par toutes les agences) ; résolution de l'agence active dans
  `TenantContextMiddleware` (`User.current_agency_id`, superuser/role
  level 0 bypass). Routeur `/api/v1/agences` : liste, CRUD, switch
  (`POST /{id}/activer` persiste `current_agency_id`), `/moi`,
  `/comparatif/tableau` (dashboard comparatif inter-agences :
  utilisateurs, tiers, missions, factures…), `/{id}/tableau-de-bord`,
  `/{id}/utilisateurs` (affectation). `Agency` gagne `company_id`
  (isolement tenant), `parent_id`, `type_agence` (SIEGE/AGENCE/
  EXTENSION/BUREAU). `agency_id` ajouté sur `tiers` (hérité
  Client/Fournisseur/Partenaire), `camions`, `conducteurs`, `missions`,
  `vehicules`, `navires`, `escales`, `conteneurs`, `factures`, `tours`,
  `livraisons` - migration 118. Frontend : `agencesAPI`, sélecteur du
  header désormais branché sur le backend (avant : localStorage
  cosmétique), page `/agences` (référentiel + comparatif + effectifs +
  switch). Permissions catalogue `agences.*` : `/moi` expose
  `peut_gerer_reseau`/`peut_voir_pilotage`/`peut_voir_comptes`/
  `peut_gerer_comptes` évalués via `can()` - les onglets sensibles sont
  masqués côté UI. Grants : AUDITEUR `agences.*.read`, DAF
  `agences.pilotage.read` (migration 119). Consolidation : `/admin/agencies`
  et `/admin-agency` sont des redirections vers `/agences` ; l'ancien
  routeur `admin_agency.py` (`/api/v1/admin/agencies`) reste monté pour
  compat API mais n'a plus de consommateur frontend (tenant_enforcement
  scope déjà `Agency.company_id`). Seules les tables dotées d'`agency_id`
  sont filtrées - les modules `*_deep` restent globaux (extension
  incrémentale possible). **Extension mig 133** : `agency_id` ajouté sur
  les tables transactionnelles magasin/transport prioritaires (stocks,
  mouvements_stocks, stock_alerts/returns/valuations, consignment_stocks,
  magasinb_goods_receipts/stock_counts, transportb_dispatches/pods,
  transport_atelages/pannes, parc_mouvements, frais_missions,
  avances_missions) - 26 classes scopées agence au total. Les lignes
  existantes restent `NULL` = partagées ; les nouvelles écritures sont
  estampillées avec l'agence active.
- Validation PostgreSQL : environnement local sans serveur PG ni Docker ;
  schéma validé par `create_all` SQLite (986 tables, 0 erreur via
  `import app.main`)
- ~~e2e Playwright~~ : fait en local - `playwright.config.ts` (timeout
  120 s : `next dev` compile les routes à la demande) + `auth.spec.ts`
  (**7 verts** : login, erreur 401, logout, RBAC admin + magasinier +
  CLIENT_B2B → `/client-portal` via rôle `CLIENT_B2B` seedé et règle
  d'atterrissage dans `src/lib/auth.ts`) + `process-end-to-end.spec.ts`
  réécrit sur l'UI réelle (**7 verts** : chaîne de domaines
  port→douane→magasin→transport→finance + pages transverses `/metier`,
  `/metier/calculs`, `/referentiels`, `/outils` + vrai appel calculateur
  congés). Login e2e : `page.press(password, 'Enter')` + fallback clic -
  un overlay d'intro (`fixed inset-0 z-[100]`) intercepte parfois le clic
  submit. Backend `/auth/login` : rate-limit slowapi 10/min - lancer le
  backend avec `E2E_MODE=1` (Settings) pour désactiver le limiteur pendant
  les suites e2e ; jamais en production.
  `NEXTAUTH_URL=http://localhost:3000` doit être dans `.env.local` (et le
  frontend sur le port 3000) sinon `signOut` redirige vers une URL morte.
  Commande : `node node_modules/@playwright/test/cli.js test`
  (channel chrome système - téléchargement chromium impossible).
