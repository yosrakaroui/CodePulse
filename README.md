# CodePulseAI

Plateforme d'analyse statique et de qualité de code source. Backend Django/DRF,
frontend React/TypeScript, PostgreSQL, Redis et Celery, exécution des tests de
projet dans une sandbox Docker isolée.

> Les findings produits sont des **motifs heuristiques à vérifier**, pas des
> vulnérabilités confirmées. Les limites de chaque analyse sont exposées dans
> l'API et les rapports.

## État du projet

Construction incrémentale par phases. Voir la section « Vérifications » pour
les commandes réellement exécutées.

- Phase 1 : socle (validée)
- Phase 2 : comptes, projets et imports ZIP/Git sécurisés (validée)
- Phase 3 : analyse statique asynchrone et findings (validée)
- Phase 4 : tableau de bord et historique (validée)
- Phase 5 : import SonarQube en lecture seule via l'API Web (validée)
- Phase 5b : exécution de tests en sandbox Docker (validée)
- Phase 6 : rapports JSON, HTML et PDF générés à la demande (validée)
- Phase 7 : frontend TanStack Start connecté au backend réel (validée)
- Complément SonarQube : analyseurs externes Semgrep/ESLint sandboxés, scanner
  SonarQube optionnel et profil Compose SonarQube Community (validé)
- Phase 8 : assistant IA optionnel, CI/CD et déploiements GitLab en lecture
  seule (implémentée le 2026-10-25, désactivée par défaut)
- Phase 9 : durcissement final (à faire).

L'import SonarQube reste en lecture seule. Un scanner SonarQube optionnel,
désactivé par défaut, peut en plus envoyer les sources filtrées au serveur
configuré ; il s'exécute uniquement dans la sandbox Docker et n'exécute jamais
le code du projet.

## Prérequis

- Docker Engine / Docker Desktop avec Compose v2
- Node.js 22+ (ou l'image `node:24-alpine` utilisée par Compose) pour le
  frontend
- Python 3.12 pour le développement backend hors Docker

## Démarrage

```bash
cp .env.example .env
# Remplacer DJANGO_SECRET_KEY et POSTGRES_PASSWORD par des valeurs aléatoires.
docker compose up -d --build
```

L'API écoute sur `http://localhost:8000`. La documentation OpenAPI est activée
en développement sur `/api/docs/`. Le service Compose `frontend` sert
l'application sur `http://localhost:8080` et lit l'API via `VITE_API_URL`
(défaut `http://localhost:8000/api`). Les origines CORS par défaut sont
`http://localhost:5173` et `http://localhost:8080`, sans credentials.

Points de contrôle :

```bash
curl -fsS http://localhost:8000/api/health/live/
curl -fsS http://localhost:8000/api/health/ready/
docker compose ps
```

Le projet Compose s'appelle `codepulseai-dev` pour ne pas entrer en collision
avec d'autres projets Docker locaux nommés `codepulseai`.

## Tests et qualité

```bash
make lint
make test-backend
```

Ou directement :

```bash
docker compose run --rm -e DJANGO_SETTINGS_MODULE=config.settings.test backend pytest
docker compose run --rm backend ruff check .
docker compose run --rm backend black --check .
```

Frontend (Node.js 22+) :

```bash
cd frontend
npm ci
npx tsc --noEmit
npm run lint
npx vitest run
npm run build
```

Les 14 tests d'intégration de la sandbox (`-m sandbox`) sont ignorés par
défaut. Ils nécessitent un démon Docker accessible et les images construites ;
ils n'exécutent que des conteneurs jetables et vérifient l'isolation réelle
(UID, réseau, secrets, cgroups, délai, nettoyage), ainsi que Semgrep, ESLint et
le scanner SonarQube :

```bash
bash sandbox/build.sh
docker compose exec -T \
  -e DJANGO_SETTINGS_MODULE=config.settings.test \
  -e RUN_SANDBOX_TESTS=1 \
  -e SANDBOX_ENABLED=true \
  -e SEMGREP_ENABLED=true \
  -e ESLINT_ENABLED=true \
  backend pytest -m sandbox \
  testing/tests/test_sandbox_integration.py \
  analysis/tests/test_sandbox_analyzers_integration.py -q
```

Le scanner SonarQube réussi n'est pas couvert par ces tests sans serveur : il a
été vérifié séparément contre une instance SonarQube Community réelle (voir
« Vérifications exécutées »).

## Intégration continue (GitLab CI)

Le fichier `.gitlab-ci.yml` définit quatre étapes (`lint`, `test`, `build`,
`security`) et sept jobs :

- `backend-lint` : `black --check` et `ruff check` dans `backend/`.
- `backend-test` : PostgreSQL 16 et Redis 7 en services, attente de leur
  disponibilité, `manage.py check`, `makemigrations --check --dry-run`,
  `spectacular --validate`, puis `pytest --cov` avec
  `--timeout=60 --timeout-method=thread` (pytest-timeout).
- `sandbox-tests` : **manuel** (`when: manual`, `allow_failure: true`), tagué
  `docker`, avec Docker-in-Docker privilégié. Il construit les trois images
  sandbox et exécute `RUN_SANDBOX_TESTS=1 SANDBOX_ENABLED=true
  SEMGREP_ENABLED=true ESLINT_ENABLED=true pytest -m sandbox` sur les tests
  d'isolation, Semgrep, ESLint et les délais/troncatures du scanner. Le scanner
  SonarQube réel (avec serveur) reste hors CI. Sans runner tagué `docker`, ce
  job reste non exécuté sans bloquer la pipeline.
- `frontend` : Node 24 Alpine, `npm ci`, `tsc --noEmit`, `eslint`, `vitest run`
  et `vite build`.
- `compose-config` : `docker compose config -q` avec un `.env` éphémère copié
  depuis `.env.example`, puis supprimé (contenu jamais affiché).
- `trivy` : scan `fs` des vulnérabilités et misconfigurations HIGH/CRITICAL,
  avec `--exit-code 1`.
- `detect-secrets` : `detect-secrets-hook` sur les fichiers suivis par Git,
  avec le baseline audité `.secrets.baseline` (fixtures de test marquées comme
  faux positifs).

Les images sont versionnées (`python:3.12-slim`, `node:24-alpine`,
`postgres:16-alpine`, `redis:7-alpine`, `docker:29-cli`, `docker:29-dind`,
`aquasec/trivy:0.76.1`). Les caches pip et npm sont limités à `.cache/` et
indexés sur les fichiers de dépendances. Aucun mot de passe de base n'est
défini dans le YAML : le PostgreSQL de test utilise l'authentification
`trust`, sur un réseau de service isolé et éphémère.

État constaté le 2026-10-25 : `trivy fs` (mêmes options, base mise à jour le
2026-10-25) sort en code 0 — 0 vulnérabilité HIGH/CRITICAL et 0
misconfiguration sur les cinq Dockerfiles (backend, frontend, sandbox Python,
sandbox Node et sandbox SonarQube).
Le lockfile `bun.lock` inutilisé a été supprimé, `vite` est épinglé à 8.1.6 et
`zod` à 4.6.7. Ce scan du système de fichiers ne couvre pas les images : leurs
résultats, distincts, sont détaillés dans « Trivy sur les images ».

## API actuelle

- Authentification : `/api/auth/register/`, `/api/auth/login/`,
  `/api/auth/refresh/`, `/api/auth/logout/`, `/api/auth/me/`.
- Projets : `GET|POST /api/projects/`, `GET|PATCH|DELETE /api/projects/{id}/`,
  `GET /api/projects/{id}/files/` (filtres `language` et `q`) et
  `GET /api/projects/{id}/files/{file_id}/` (contenu d'un fichier ; endpoint
  additif ajouté en phase 7). Le champ `sonarqube_project_key` (facultatif)
  associe le projet à une clé SonarQube.
- Import ZIP : `POST /api/projects/import/zip/` en `multipart/form-data`,
  synchrone, réponse `201`.
- Import Git : `POST /api/projects/import/git/` avec une URL HTTPS publique,
  réponse `202`, traitement asynchrone par Celery.
- Analyses : `GET|POST /api/projects/{project_id}/analyses/`,
  `GET /api/analyses/{id}/`, `GET /api/analysis/capabilities/` (dont l'état de
  l'import SonarQube).
- Findings : `GET /api/projects/{project_id}/findings/` (filtres `run`,
  `include_history`, `severity`, `category`, `analyzer`, `q`, `favorites`) et
  `GET /api/findings/{id}/`.
- Favoris : `POST|DELETE /api/findings/{id}/favorite/`, idempotents ; le champ
  `is_favorite` est exposé dans les findings.
- Tableau de bord : `GET /api/dashboard/`, `GET /api/dashboard/history/` et
  `GET /api/projects/{project_id}/dashboard/`.
- Tests : `GET|POST /api/projects/{project_id}/test-runs/` (filtre `status`),
  `GET /api/test-runs/{id}/` et `GET /api/testing/capabilities/`.
- Rapports : `GET /api/analyses/{id}/report/` (JSON),
  `GET /api/analyses/{id}/report.html` et
  `GET /api/analyses/{id}/report.pdf`, pour une analyse terminée du
  propriétaire.
- GitLab (lecture seule) : `GET /api/integrations/gitlab/status/`,
  `GET /api/projects/{id}/gitlab/pipelines/`,
  `GET /api/projects/{id}/gitlab/pipelines/{pipeline_id}/`,
  `GET /api/projects/{id}/gitlab/environments/` et
  `GET /api/projects/{id}/gitlab/deployments/`.
- Assistant IA : `GET /api/assistant/status/`,
  `GET /api/projects/{id}/assistant/messages/`,
  `POST /api/projects/{id}/assistant/findings/{finding_id}/explain/`,
  `POST /api/projects/{id}/assistant/findings/{finding_id}/fix/`,
  `POST /api/projects/{id}/assistant/snippet/` et
  `POST /api/projects/{id}/assistant/ask/`.

L'import ZIP ne décompresse rien sur disque : les entrées sont lues en mémoire
avec des limites de taille, de nombre de fichiers et de taux de compression.
Les chemins absolus, `..`, les liens symboliques, archives chiffrées, fichiers
spéciaux et doublons sont refusés. Les dossiers générés (`.git`, `node_modules`,
`venv`, etc.) et les fichiers de secrets (`.env`, clés privées) sont ignorés.

L'import Git accepte uniquement HTTPS sur le port 443, sans identifiants dans
l'URL, avec un hôte public vérifié par DNS. Le clone est `--bare --depth 1`,
sans checkout, avec protocoles non HTTPS interdits, hooks et redirections
désactivés, environnement minimal, délai et taille bornés, puis nettoyage du
répertoire temporaire.

## Analyse statique (phase 3)

`POST /api/projects/{project_id}/analyses/` crée une exécution `pending` et la
met en file Celery (`analysis.run_project`) ; la réponse est `202`. Une seule
exécution `pending` ou `running` peut exister par projet (contrainte
PostgreSQL). Les cas suivants sont refusés en `409` : `analysis_in_progress`,
`project_not_ready`, `project_empty`, `analysis_disabled`. Si la file Celery est
indisponible, la réponse est `503 analysis_unavailable` et l'exécution est
marquée `failed`.

L'exécution passe de `pending` à `running`, puis `completed` ou `failed` ; les
exécutions bloquées sont marquées `failed` après `ANALYSIS_STALE_SECONDS`. Le
détail expose l'état de chaque analyseur, les comptes par sévérité, les
avertissements, le nombre de fichiers analysés, la troncature et la durée.

Analyseurs intégrés, sans appel externe et sans clé API :

- `detect_secrets` : détection de secrets par motifs et entropie ;
- `python_ast` : règles de sécurité et de qualité via le module `ast` ;
- `javascript` : règles regex pour JavaScript/TypeScript ;
- `radon` : complexité cyclomatique et indice de maintenabilité.

Les analyseurs internes n'importent ni n'exécutent le code du projet :
`ast.parse` et Radon ne font qu'analyser la syntaxe ; `detect_secrets`
travaille sur une copie temporaire supprimée ensuite ; le JavaScript est lu
ligne par ligne. Semgrep et ESLint sont des analyseurs externes facultatifs
exécutés uniquement dans la sandbox Docker (voir la section suivante) ; ils
sont exposés par `/api/analysis/capabilities/` avec `sandboxed: true`.

Les résultats sont bornés globalement et par fichier
(`ANALYSIS_MAX_FINDINGS`, `ANALYSIS_MAX_FINDINGS_PER_FILE`,
`ANALYSIS_MAX_WARNINGS`) ; toute troncature est signalée. Les findings sont des
heuristiques à vérifier, pas des vulnérabilités confirmées. Les valeurs de
secrets ne sont jamais conservées : l'extrait est remplacé par un texte masqué
et les métadonnées sont limitées au type et à l'état de vérification.

## Analyseurs externes sandboxés : Semgrep et ESLint

Semgrep et ESLint sont **désactivés par défaut** et s'exécutent uniquement dans
la sandbox Docker, jamais dans le worker Django. Même activés, ils ne peuvent
pas charger une configuration, un plugin ou un fichier du projet :

- `SEMGREP_ENABLED=true` (`SEMGREP_TIMEOUT_SECONDS`, défaut 120) ;
- `ESLINT_ENABLED=true` (`ESLINT_TIMEOUT_SECONDS`, défaut 120) ;
- `SANDBOX_SEMGREP_IMAGE` et `SANDBOX_ESLINT_IMAGE`, construites par
  `bash sandbox/build.sh` (Semgrep 1.182.1 ; ESLint 10.13.0).

La configuration est embarquée dans l'image et imposée par l'application :

- Semgrep utilise `--config /opt/codepulse/semgrep/rules.yml`,
  `--metrics=off` et `--disable-version-check`. Les règles du dépôt
  (`.semgrep.yml`, `.semgrep/`, `.semgrepignore`) sont exclues de l'archive et
  ne sont jamais lues.
- ESLint utilise `--no-config-lookup` avec la configuration plate
  `/opt/codepulse/eslint/eslint.config.mjs` et ses plugins applicatifs. Les
  `eslint.config.*`, `.eslintrc*`, le champ `eslintConfig` de `package.json`,
  `package.json` et `node_modules` sont exclus de l'archive : ni la
  configuration ni les scripts du projet ne sont exécutés.

Le projet peut toutefois contenir un fichier `.semgrep.yml` ou
`eslint.config.js` actif : il est ignoré et exclu, jamais exécuté. Un test réel
vérifie qu'un projet malveillant ne déclenche ni sentinelle, ni règle
« pwned », ni script `postinstall`.

La sortie JSON est bornée avant lecture (`SANDBOX_RESULTS_MAX_BYTES`), les
chemins sont normalisés vers l'archive et les valeurs de secrets sont masquées.
Chaque analyseur produit un statut `completed`, `failed`, `skipped` ou
`unavailable` dans `analyzer_status`, avec `sandboxed: true`,
`executes_project_code: false`, la durée et les avertissements. Si Docker ou
l'image est indisponible, l'analyseur est marqué `unavailable` avec sa raison
et l'analyse interne continue : un échec externe ne fait pas échouer
l'exécution.

La sandbox applique `--network none`, `--read-only`, `--user 1000:1000`,
`--cap-drop ALL`, `no-new-privileges`, 1 CPU, 512 Mio de mémoire, 256 PIDs,
`--tmpfs /workspace` (64 Mio) et `/tmp` (128 Mio, `noexec`). Le conteneur est
supprimé dans un `finally`. `/api/analysis/capabilities/` expose les images,
les délais, les limites, `sandboxed_analyzers` et la note d'exécution ; la
modale « Lancer une analyse » affiche le badge « sandbox Docker » et le statut
de chaque analyseur.

## Tableau de bord et historique (phase 4)

Trois lectures distinctes, toutes calculées depuis les lignes `Finding`
réellement stockées (jamais depuis les compteurs mis en cache sur l'exécution) :

- **Courant** (`GET /api/dashboard/`) : pour chaque projet, seule la dernière
  analyse terminée est retenue (`latest_completed_run_per_project`). Les
  analyses échouées, en attente ou en cours n'y contribuent pas.
- **Historique** : toutes les analyses terminées. Un finding récurrent est
  compté à chaque exécution (observations cumulées, sans déduplication). C'est
  un volume d'observations, pas un nombre de problèmes distincts.
- **Tendance** : agrégation quotidienne des analyses terminées et des findings
  observés sur `trend_days` (7 à 90 jours, défaut 30).

Endpoints et paramètres :

- `GET /api/dashboard/?recent=10&trend_days=30` : compteurs projets, courant,
  historique, exécutions récentes (tous statuts) et tendance.
- `GET /api/projects/{project_id}/dashboard/?timeline=20` : fiche projet,
  exécution active, dernière analyse avec catégories/analyseurs/top fichiers,
  analyse précédente, `delta` et historique du projet.
- `GET /api/dashboard/history/?project=&status=&date_from=&date_to=` :
  historique paginé (`page_size` jusqu'à 100), résumé cohérent avec les filtres.
  Les dates portent sur `created_at` ; le résumé ne compte les findings que des
  exécutions terminées.

Le `delta` compare uniquement les deux dernières analyses terminées. Il est
marqué `comparable: false` si le nombre de fichiers analysés diffère ou si l'une
des deux exécutions est tronquée. Même comparable, il ne prouve pas une
amélioration : le code source peut avoir changé entre les deux analyses. Cette
limite est renvoyée dans le champ `notes` de l'API.

Les favoris de findings sont persistants et propres à chaque utilisateur
(`FindingFavorite`, contrainte d'unicité `(user, finding)`). `POST` et `DELETE`
sont idempotents ; `?favorites=true` respecte le périmètre courant/historique
des findings.

## SonarQube : import en lecture seule et scanner optionnel

Deux modes indépendants, tous deux désactivés par défaut :

1. **Import en lecture seule** : CodePulseAI interroge l'API Web d'une instance
   existante et récupère les issues déjà calculées. Aucune source n'est
   envoyée, aucun scanner n'est lancé.
2. **Scanner sandboxé optionnel** : `sonar-scanner` s'exécute dans la sandbox
   Docker avec une configuration imposée par l'application, puis **envoie les
   sources filtrées au serveur SonarQube configuré**. L'import lit ensuite les
   issues produites. Le code du projet n'est jamais exécuté, mais il quitte
   l'infrastructure CodePulseAI : cette sortie de source est annoncée par
   `source_egress: true` dans les capabilities.

Les variables `SONARQUBE_ENABLED` et `SONARQUBE_TOKEN` sont communes. Le
scanner exige en plus `SONARQUBE_SCANNER_ENABLED=true`.

### Import en lecture seule

Activation, désactivée par défaut (aucun appel réseau dans ce cas) :

- `SONARQUBE_ENABLED=true` ;
- `SONARQUBE_URL` : URL HTTP(S) de l'instance, éventuellement avec un préfixe
  de chemin ; HTTP n'est accepté qu'avec
  `SONARQUBE_ALLOW_INSECURE_HTTP=true` (développement local) ;
- `SONARQUBE_TOKEN` : jeton fourni uniquement par variable d'environnement,
  jamais renvoyé par l'API ni journalisé. Il est facultatif si l'instance
  autorise la lecture anonyme, mais un jeton en lecture est recommandé ;
- `SONARQUBE_TIMEOUT_SECONDS` : 1 à 60, défaut 10 ;
- `SONARQUBE_MAX_ISSUES` : 1 à 1000, défaut 200 ;
- `SONARQUBE_VERIFY_TLS` : vérification du certificat, `true` par défaut.
  La désactiver (`false`) est réservé au développement local.

La clé de projet SonarQube se configure par projet via
`PATCH /api/projects/{id}/` avec `sonarqube_project_key` (1 à 400 caractères
parmi `A-Z a-z 0-9 _ . : -`, ou chaîne vide). Sans clé, l'import est ignoré et
l'état de l'analyseur indique `skipped` / `project_key_missing`.

Déroulement : après les analyseurs internes, CodePulseAI appelle
`GET /api/issues/search` avec `componentKeys`, `resolved=false` et une
pagination bornée (100 par page, 20 pages maximum). Seules les issues dont le
fichier existe dans le projet CodePulseAI sont conservées ; les autres sont
comptées et un avertissement `unknown_components` est ajouté. Le chemin, la
ligne, la colonne, la sévérité et la catégorie sont normalisés ; l'extrait est
relu depuis la copie locale du fichier, jamais depuis SonarQube. Les issues
résolues ne sont pas importées.

Correspondances de sévérité : `BLOCKER` → `critical`,
`CRITICAL`/`HIGH` → `high`, `MAJOR`/`MEDIUM` → `medium`,
`MINOR`/`LOW` → `low`, `INFO` → `info`. Catégories :
`VULNERABILITY`/`SECURITY_HOTSPOT` → `security`, `BUG` → `reliability`,
`CODE_SMELL` → `maintainability`, avec repli sur les `impacts` MQR des
versions récentes.

Dégradation : en cas d'erreur réseau, d'authentification, de redirection ou de
réponse invalide, l'analyseur `sonarqube` passe à `failed` avec un message
générique ; les findings internes sont conservés et l'exécution peut rester
`completed`. Un import SonarQube réussi peut aussi compléter une exécution dont
tous les analyseurs internes ont échoué. Les erreurs et avertissements ne
contiennent ni jeton ni corps de réponse.

L'analyseur `sonarqube` est exposé dans `analyzer_status` avec `status`,
`findings`, `warnings`, `truncated`, `duration_ms` et, le cas échéant,
`reason`/`error`. Son `files_scanned` vaut `0` : ce compteur ne décrit que les
fichiers lus par les analyseurs internes. L'import est borné par
`SONARQUBE_MAX_ISSUES`, la limite globale de findings et les limites par
fichier ; toute troncature est signalée (`findings_truncated`).
`/api/analysis/capabilities/` annonce `requires_network`, `read_only_imports:
["sonarqube"]` et `source_egress`, qui vaut `true` uniquement si le scanner est
activé et disponible, `false` sinon.

Sécurité réseau de l'import : URL validée (HTTP(S), hôte requis, pas
d'identifiants, de requête, de fragment ni de segment `..`), redirections HTTP
refusées, TLS vérifié par défaut, délai et taille de réponse bornés (2 Mio),
requêtes `GET` uniquement. Le jeton est envoyé en Basic auth (nom
d'utilisateur, mot de passe vide), comme attendu par l'API SonarQube.

### Scanner SonarQube sandboxé (optionnel)

Activation :

- `SONARQUBE_SCANNER_ENABLED=true` (exige `SONARQUBE_ENABLED=true` et un jeton) ;
- `SANDBOX_SONAR_IMAGE` : image `codepulseai/sonar-scanner:local` construite
  par `bash sandbox/build.sh` (SonarScanner CLI 8.1.0, JRE 21, Node.js 22) ;
- `SONARQUBE_SCANNER_TIMEOUT_SECONDS` : 1 à 900, défaut 240 ;
- `SANDBOX_SONAR_NETWORK` : réseau Docker interne partagé avec le serveur
  (`codepulseai_sonar` par défaut).

Déroulement : l'archive filtrée est envoyée sur l'entrée standard du conteneur.
La commande impose `-Dproject.settings=/opt/codepulse/sonar/sonar-project.properties`,
`sonar.projectKey`, `sonar.host.url`, l'attente du quality gate et un délai de
quality gate borné. Le fichier de configuration embarqué impose
`sonar.projectBaseDir=/workspace`, `sonar.sources=.`, exclut les fichiers de
configuration d'analyseurs et `sonar-project.properties`, désactive SCM,
utilise le JRE et Node.js de l'image (`skipJreProvisioning`, `nodejs.executable`)
et borne le tas Node à 512 Mio. Le `sonar-project.properties` du projet est
donc ignoré, y compris une clé `sonar.projectKey` piégée.

La sandbox du scanner : `--network codepulseai_sonar` (réseau interne, aucune
sortie Internet), `--read-only`, `--user 1000:1000`, `--cap-drop ALL`,
`no-new-privileges`, 1 CPU, **1,5 Gio de mémoire**, **512 Mio de `/tmp`** et
256 PIDs. 1 Gio échoue réellement (le pont Node.js des analyseurs JS/TS ne
démarre pas) ; 1,5 Gio est le minimum vérifié. Les sources et la configuration
ne sont pas montées depuis l'hôte ; le conteneur est supprimé dans un
`finally`, y compris après un délai.

Statuts : `completed` (exit 0), `completed` avec avertissement
`quality_gate_failed` (exit 1, issues importées), `failed`
(`scanner_failed`, `scanner_timeout`, `sandbox_unavailable`), `unavailable`
(image absente, jeton manquant, intégration désactivée) ou `skipped`
(scanner désactivé ou clé de projet absente/invalide). Un scanner en échec est
signalé dans `analyzer_status.sonarqube.scanner` sans faire échouer les
analyseurs internes ; les sources déjà envoyées ne peuvent pas être « annulées »
côté serveur. Le token n'apparaît jamais dans la commande, la sortie, les
avertissements ou la base : il est transmis par `--env SONAR_TOKEN` depuis
l'environnement du worker.

### Profil Compose SonarQube Community (optionnel)

Le profil `sonarqube` démarre SonarQube Community, PostgreSQL et un job
d'initialisation :

```bash
# Renseigner des valeurs fortes et uniques dans .env, puis :
docker compose --profile sonarqube up -d
docker compose --profile sonarqube ps
```

Volumes persistants : `sonarqube_data`, `sonarqube_extensions`,
`sonarqube_logs` et `sonarqube_db_data`. Au premier démarrage, `sonarqube-init`
change le mot de passe `admin` en utilisant `SONARQUBE_ADMIN_PASSWORD`, sans
valeur par défaut dans le dépôt. La politique SonarQube est vérifiée avant
l'appel (au moins 12 caractères, minuscule, majuscule et chiffre) ; le mot de
passe admin n'est jamais utilisé comme jeton.

Créer ensuite un jeton dans **Mon compte > Sécurité** (ou via
`POST /api/user_tokens/generate`), puis le fournir uniquement par
`SONARQUBE_TOKEN` dans l'environnement du backend/worker. En profil Compose,
utiliser `SONARQUBE_URL=http://sonarqube:9000` et
`SONARQUBE_ALLOW_INSECURE_HTTP=true` en développement local uniquement. Le
serveur SonarQube est attaché au réseau interne `codepulseai_sonar` pour le
scanner et au réseau Compose par défaut pour son administration ; le scanner,
lui, n'a aucun accès Internet.

Arrêt sans perte de données : `docker compose --profile sonarqube stop`.
Suppression complète : `docker compose --profile sonarqube down -v` (les
volumes et donc l'historique SonarQube sont supprimés).

## Exécution des tests en sandbox (phase 5b)

Les tests d'un projet s'exécutent uniquement dans un conteneur Docker jetable.
Le code du projet n'est jamais importé ni exécuté par Django, le worker Celery
ou la base : les fichiers déjà stockés sont empaquetés en mémoire dans une
archive tar, envoyée sur l'entrée standard du conteneur, puis extraite dans un
`tmpfs` `/workspace`. Aucun volume hôte, aucun socket Docker et aucune variable
d'environnement de l'hôte ne sont montés ou transmis.

Activation, désactivée par défaut :

- `SANDBOX_ENABLED=true` ;
- `SANDBOX_PYTHON_IMAGE` et `SANDBOX_NODE_IMAGE` : images construites par
  `bash sandbox/build.sh` (pytest 9.1.1, pytest-cov 7.1.0 ; Jest 29.7.0,
  Vitest 3.2.4) ;
- `SANDBOX_TIMEOUT_SECONDS` (1 à 900, défaut 180) ;
- `SANDBOX_CPUS` (0,1 à 8, défaut 1), `SANDBOX_MEMORY_MB` (64 à 8192, défaut
  512), `SANDBOX_PIDS_LIMIT` (16 à 4096, défaut 256) ;
- `SANDBOX_RESULTS_MAX_BYTES` (défaut 5 Mio) et `SANDBOX_LOG_MAX_CHARS`
  (défaut 100 000) bornent la sortie conservée ; la sortie transmise par le
  conteneur est plafonnée au plus petit des deux (4 octets par caractère) ;
- `SANDBOX_MAX_SOURCE_FILES` (défaut 2 000) et `SANDBOX_MAX_SOURCE_BYTES`
  (défaut 20 Mio).

### Découverte et frameworks

Seuls trois frameworks sont allowlistés, avec une commande fixe ; l'API
n'accepte aucun champ de commande libre :

| framework | commande |
| --- | --- |
| pytest | `python -m pytest -q --color=no --tb=short --capture=tee-sys -p no:cacheprovider` |
| Jest | `jest --ci --runInBand --colors=false --testTimeout=30000` |
| Vitest | `vitest run --globals --no-color --reporter=default --testTimeout=30000` |

La découverte lit au plus 5 000 chemins et le `package.json` racine (≤ 200 Ko) :
pytest si un fichier `test_*.py`, `*_test.py`, `conftest.py` ou `pytest.ini`
existe ; Jest/Vitest selon les dépendances et le script `test` de
`package.json`. Des fichiers `.test.*`, `.spec.*` ou `__tests__` sans
métadonnées JavaScript proposent Jest par défaut avec un avertissement. Sans
framework détecté, la création répond `409 test_framework_unavailable`.

### API

- `POST /api/projects/{project_id}/test-runs/` accepte uniquement `framework`
  (facultatif), crée une exécution `pending` et renvoie `202` ; la tâche Celery
  `testing.run_project_tests` exécute la sandbox. Un champ inconnu répond
  `400`.
- `GET /api/projects/{project_id}/test-runs/?status=` liste l'historique du
  projet ; `GET /api/test-runs/{id}/` retourne le détail avec la sortie
  assainie. Toutes les lectures sont limitées au propriétaire du projet.
- `GET /api/testing/capabilities/` expose les frameworks, images, limites,
  paramètres d'isolation et un avertissement.

Erreurs : `409 project_not_ready`, `project_empty`,
`test_framework_unavailable`, `test_run_in_progress` (avec
`details.test_run_id`) ; `503 sandbox_disabled`, `sandbox_unavailable` (Docker
ou image absents) et `test_service_unavailable` (file Celery indisponible,
exécution marquée `failed`). Une seule exécution `pending`/`running` par projet
est garantie par une contrainte PostgreSQL et renvoyée en `409`.

### Isolation du conteneur

`docker run -i --rm`, sans volume ni socket, avec `--network none`,
`--read-only`, `--user 1000:1000`, `--cap-drop ALL`,
`--security-opt no-new-privileges`, `--pids-limit`, `--memory` et
`--memory-swap` égaux, `--cpus`, `--stop-timeout 1`, `--tmpfs /workspace`
(64 Mio, `uid=1000,gid=1000`) et `--tmpfs /tmp` (128 Mio, `noexec`). Seule
`CODEPULSE_OUTPUT_BYTES` est ajoutée à l'environnement du conteneur. Un label
`codepulse.test_run` identifie le conteneur ; `docker rm -f` s'exécute dans un
`finally`, y compris après un délai dépassé (le groupe de processus est tué).

La racine est en lecture seule ; `/etc/shadow`, `/var/run/docker.sock`,
`/sandbox_sources` et `/sandbox_results` sont inaccessibles. Les deux images
déclarent aussi `USER 1000:1000` : même lancées sans `--user`, elles ne
tournent pas en root. Ces propriétés ont été vérifiées par des tests réels,
pas seulement par la présence des options.

### Sources, résultats et journaux

Avant l'envoi, les dossiers générés (`.git`, `node_modules`, environnements
virtuels, caches) sont exclus, ainsi que les noms sensibles (`.env`, `.npmrc`,
`.netrc`, `credentials.json`, clés privées, `.ssh`, `.gnupg`, `.aws`, suffixes
`.pem`/`.key`/`.p12`…) ; `.env.example` est conservé. Les fichiers sensibles ou
aux chemins invalides exclus sont comptés dans les avertissements. Dépasser les
limites de fichiers ou d'octets fait échouer l'exécution avec
`project_too_large`.

Les sorties sont analysées par framework (pytest, Jest, Vitest). Un échec de
test produit une exécution `completed` avec `error_code = tests_failed` et les
compteurs ; un problème d'infrastructure (délai, aucun test, framework absent,
échec de démarrage, OOM) produit `failed` avec `test_timeout`, `no_tests`,
`test_framework_unavailable`, `sandbox_setup_failed`, `sandbox_oom` ou
`test_command_failed`. La couverture n'est renseignée que si un rapport réel
l'a produite (`TOTAL` de pytest-cov, `All files` de la couverture JavaScript) ;
aucune estimation n'est inventée.

La sortie est nettoyée des séquences ANSI et masquée (clés privées, URL avec
identifiants, jetons Bearer/JWT, clés AWS/OpenAI, affectations
`password`/`token`/`api_key`, valeurs des réglages `*_PASSWORD`, `*_SECRET`,
`*_TOKEN`, `*_API_KEY`, `*_KEY`), puis tronquée à `SANDBOX_LOG_MAX_CHARS`. Le
conteneur borne lui-même son fichier de sortie avec `ulimit -f` et n'imprime
que `CODEPULSE_OUTPUT_BYTES`.

## Rapports d'analyse (phase 6)

Trois endpoints additifs, en lecture seule, réservés au propriétaire du projet :

- `GET /api/analyses/{id}/report/` : rapport JSON complet (`schema_version`,
  projet, analyse, synthèse, findings, limites).
- `GET /api/analyses/{id}/report.html` : rapport HTML autonome.
- `GET /api/analyses/{id}/report.pdf` : PDF généré localement par ReportLab.

Le rapport est construit à la demande depuis les findings stockés de l'analyse
et ne relance aucune analyse. Seules les analyses `completed` sont acceptées ;
`pending`, `running` et `failed` renvoient `409` avec
`error.code = "report_not_ready"` et le statut courant. Un utilisateur qui n'est
pas propriétaire du projet reçoit `404`, comme pour les autres ressources.

Les comptages (`findings_total`, sévérités, catégories, analyseurs, fichiers)
sont recalculés depuis les lignes `Finding` de l'exécution, et non depuis le
champ mis en cache `findings_count`. Les findings d'une autre exécution du même
projet ne sont pas inclus.

Chaque réponse porte `Cache-Control: private, no-store`, `Pragma: no-cache`,
`Expires: 0`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`,
`X-Robots-Tag: noindex, nofollow, noarchive` et `Vary: Authorization`. Le JSON et
le HTML sont `inline`, le PDF `attachment`, avec un nom de fichier dérivé du
projet et de l'identifiant de l'analyse. Le HTML ajoute une CSP
`default-src 'none'; style-src 'unsafe-inline'; base-uri 'none';
form-action 'none'; frame-ancestors 'none'`.

Le rapport HTML est un document autonome, sans JavaScript, sans ressource
externe et sans `|safe` ; les valeurs sont échappées par le moteur de templates
Django. Le PDF est produit dans le processus Django par ReportLab 5.1.0, avec
les polices DejaVu (`fonts-dejavu-core`) pour les accents et Unicode et un repli
Helvetica. Aucun service externe n'est appelé et aucun fichier de rapport n'est
conservé sur disque ou en base.

La section « Limites de l'analyse » est présente dans les trois formats. Elle
regroupe les limites de base (analyse statique, heuristiques, langages couverts,
fichiers exclus, absence de preuve), les plafonds configurés, la troncature
éventuelle, les analyseurs échoués ou ignorés, leurs limites propres et celles
de SonarQube. Elle est dédupliquée et bornée à 40 entrées ; l'avertissement de
non-preuve est aussi répété dans l'en-tête du rapport.

Le débit est limité par le scope `report_download`
(`THROTTLE_REPORT_DOWNLOAD`, `120/hour` par défaut).

## CI/CD et déploiements GitLab (lecture seule)

L'intégration GitLab utilise uniquement l'API REST v4, côté serveur, en lecture
seule. Elle est **désactivée par défaut** et ne fait aucun appel réseau tant que
`GITLAB_ENABLED=true`, `GITLAB_URL`, `GITLAB_ALLOWED_HOSTS` et `GITLAB_TOKEN` ne
sont pas configurés.

- Le jeton est envoyé uniquement dans l'en-tête `PRIVATE-TOKEN`, jamais dans
  l'URL, les réponses, les logs ou le frontend. Un Project Access Token
  `read_api` suffit.
- L'hôte doit figurer dans `GITLAB_ALLOWED_HOSTS` ; les redirections HTTP sont
  refusées ; TLS est vérifié par défaut (`GITLAB_VERIFY_TLS`) et HTTP non
  chiffré est refusé, sauf `GITLAB_ALLOW_INSECURE_HTTP=true` en développement.
- Pagination, enrichissement, cache et délai sont bornés
  (`GITLAB_MAX_PAGES`, `GITLAB_PAGE_SIZE`, `GITLAB_ENRICH_LIMIT`,
  `GITLAB_CACHE_SECONDS`, `GITLAB_TIMEOUT_SECONDS`). Chaque réponse expose
  `truncated` lorsque la pagination a été interrompue.
- Le chemin `groupe/projet` est enregistré par projet (migration additive
  `projects.0003_project_gitlab_project_path`) et modifiable via
  `PATCH /api/projects/{id}/` (`gitlab_project_path`). Seul le propriétaire du
  projet peut lire ses pipelines et déploiements.
- Les pages `/cicd` et `/deployments` affichent l'état réel, les erreurs
  (`503` non configuré, `404` projet introuvable) et des états vides honnêtes.
  Aucun pipeline, job ou déploiement n'est simulé. CodePulseAI ne déclenche, ne
  relance et n'annule aucun pipeline ni déploiement.

## Assistant IA (optionnel, désactivé par défaut)

L'assistant appelle un serveur **compatible OpenAI Chat Completions**
(`ASSISTANT_PROVIDER=openai_compatible`) depuis Django, avec la bibliothèque
standard (aucune dépendance HTTP supplémentaire). Il reste désactivé et la page
affiche « non configuré » tant que `ASSISTANT_ENABLED=true`,
`ASSISTANT_BASE_URL` et `ASSISTANT_MODEL` ne sont pas renseignés.
`ASSISTANT_API_KEY` est optionnelle : elle permet d'utiliser un Ollama local
(`http://host.docker.internal:11434/v1`) sans clé, ou un fournisseur externe
avec clé. Aucun service payant n'est requis.

- Quatre actions, réservées au propriétaire du projet : explication d'un
  finding, proposition de correction, explication d'un extrait de fichier et
  question sur le projet.
- Le contexte est construit côté serveur : résumé du projet, findings
  critiques/élevés et extrait borné (80 lignes et 6 000 caractères par défaut,
  `ASSISTANT_MAX_EXCERPT_LINES`, `ASSISTANT_MAX_EXCERPT_CHARS`). Le fichier
  entier n'est jamais envoyé. Les secrets connus et détectés sont masqués avec
  `common.masking` avant l'appel.
- Le prompt système traite explicitement les extraits comme des données non
  fiables, interdit de suivre leurs instructions, d'exécuter du code ou de
  reproduire un secret. Aucun code du projet n'est exécuté.
- `ASSISTANT_BASE_URL` doit être une URL HTTP(S) valide ; les redirections sont
  refusées, le délai est borné (`ASSISTANT_TIMEOUT_SECONDS`, 60 s max), la
  réponse est plafonnée à 2 MiB puis tronquée honnêtement
  (`ASSISTANT_MAX_RESPONSE_CHARS`). Les erreurs réelles sont renvoyées (`504`
  timeout, `503` injoignable, `502` réponse invalide) et ne sont jamais
  remplacées par une réponse simulée.
- L'adaptateur envoie un `User-Agent` explicite (`CodePulseAI/<version>`) :
  certains fournisseurs protégés par Cloudflare (Groq) rejettent sinon le
  `User-Agent` par défaut de Python avec un `403` « error 1010 ». Un `401` est
  signalé comme clé refusée, un `403` comme accès refusé, et un `404`
  `model_not_found` indique explicitement que `ASSISTANT_MODEL` n'existe pas ou
  n'est pas accessible.
- `ASSISTANT_MODEL` doit être un modèle réellement disponible chez le
  fournisseur ; l'application ne le devine ni ne le remplace automatiquement.
  L'état « configuré » ne vérifie pas la disponibilité du modèle, qui est
  signalée à la première requête.
- Chaque réponse est persistée dans `AIMessage` (migration additive
  `assistant.0001_initial`) avec le fournisseur et le modèle réels, puis exposée
  dans un historique borné et réservé au propriétaire. Le débit est limité par
  le scope `assistant` (`THROTTLE_ASSISTANT`, `30/hour` par défaut).
- La page `/assistant`, le panneau du dashboard et le badge de la barre latérale
  lisent l'état réel (`On`/`Off`). Les réponses sont affichées comme texte brut,
  jamais injectées en HTML ni exécutées. Sans réponse du fournisseur, aucun
  message n'est créé et aucune réponse n'est affichée.
- Limites : un seul adaptateur (`openai_compatible`), pas de streaming, pas de
  mémoire de conversation au-delà du contexte reconstruit, aucune application
  automatique de correction, aucune exécution de tests par l'assistant. La
  qualité des réponses dépend du modèle configuré ; elles ne remplacent pas une
  revue humaine.

## Frontend (phase 7, Partie B)

Le frontend TanStack Start existant a été conservé : mêmes routes, composants,
styles et interactions. Seule la couche d'accès aux données a changé
(`src/api/`) ; Supabase et les données de démonstration ne sont plus utilisés.

### Couche API et session

- Types issus du schéma OpenAPI (`src/api/generated/schema.d.ts`,
  **39 chemins**), client `fetch` typé (`src/api/client.ts`) et hooks React
  Query (`src/api/hooks.ts`).
- `VITE_API_URL` (défaut `http://localhost:8000/api`) configure l'API côté
  navigateur.
- Jeton d'accès en mémoire uniquement ; refresh token dans `sessionStorage`
  (portée à l'onglet), rotation et révocation côté backend. Les rafraîchissements
  concurrents sont dédupliqués (single-flight) ; un `401` déclenche au plus un
  refresh puis une reprise de la requête. Un refresh invalide vide la session
  et redirige vers `/login`.
- Enveloppe d'erreur `{"error":{"code","message","details","request_id"}}`
  convertie en message utilisateur. Les pages distinguent chargement, vide et
  erreur, notamment `404` (ressource absente), `409` (rapport non prêt,
  testing) et `503` (sandbox indisponible).
- Rapports JSON/HTML/PDF téléchargés par `fetch` avec le Bearer puis
  enregistrés depuis un blob ; le nom réel vient de `Content-Disposition`.
- Analyses `202` + polling, imports ZIP `201` / Git `202`, findings avec
  filtres et favoris, dashboard, historique, testing, rapports, CI/CD,
  déploiements et assistant IA sont branchés sur l'API réelle.
- Les pages `/cicd`, `/deployments` et `/assistant` affichent l'état réel de
  leur intégration (`On`/`Off` dans la barre latérale), les erreurs backend et
  des états vides honnêtes ; aucun pipeline, déploiement ou message d'assistant
  n'est simulé.
- Les fonctions toujours non exposées par le backend (OAuth social,
  réinitialisation du mot de passe, notifications, thème clair) affichent un
  état explicitement indisponible ; aucune donnée n'est simulée.

### Configuration et Docker

- `frontend/.env.example` : `VITE_API_URL`. Racine : même variable. Backend :
  `CORS_ALLOWED_ORIGINS` et
  `CORS_EXPOSE_HEADERS = ["Content-Disposition"]`.
- Service Compose `frontend` (cible `dev`, Node 24, Vite sur
  `0.0.0.0:8080`, healthcheck, volume `frontend_node_modules`) ; il démarre
  après un backend sain.
- Le build de production cible Cloudflare (`nitro`, preset
  `cloudflare-module`). Compose sert donc le serveur de développement Vite ;
  un hébergement de production doit utiliser la cible Cloudflare ou un preset
  Node.
- Sous Windows, un redémarrage du service `frontend` peut être nécessaire
  pour que Vite recharge un module modifié sur le bind mount.

### Écarts frontend/backend et résolutions

| Écart | Résolution |
| --- | --- |
| Contenu d'un fichier absent de l'API (éditeur) | Endpoint additif `GET /api/projects/{id}/files/{file_id}/`, testé, schéma mis à jour |
| `LoginResponse` absent du schéma | Sérialiseur ajouté ; types régénérés |
| Findings filtrables par une seule catégorie | Une requête par catégorie (`security`, `secrets`) ; mention « affichage limité aux 100 premiers résultats par catégorie » si `next` existe |
| Aucun finding Reliability sans SonarQube | État vide honnête, aucun mock |
| `Content-Disposition` non lisible par le navigateur | `CORS_EXPOSE_HEADERS` côté Django ; noms de fichiers réels vérifiés |
| Découverte de testing projet → `409` même si un framework existe globalement | Message d'erreur réel affiché ; capacités, limites et isolation lues depuis l'API |
| Modules non exposés (social, reset, notifications, thème clair) | États indisponibles explicites, aucun faux succès |
| Intégrations GitLab et assistant IA non configurées par défaut | Statut `On`/`Off` réel, message backend affiché, formulaires désactivés ou vides sans données simulées |
| Sessions multi-onglets | Refresh token en `sessionStorage`, portée à l'onglet ; mention UI mise à jour |
| Build Cloudflare incompatible avec un serveur Node Compose | Service `frontend` en mode dev Vite pour le développement local |

## Screenshots

These screenshots use a fake demo account and sample project.

### Sign in
![CodePulse sign-in screen](docs/screenshots/01-sign-in.png)

### Create an account
![CodePulse sign-up screen](docs/screenshots/02-sign-up.png)

### Dashboard
![CodePulse dashboard](docs/screenshots/03-dashboard.png)

### Import a project
![Project import](docs/screenshots/04-project-import.png)

### Run an analysis
![Run analysis](docs/screenshots/05-run-analysis.png)

### Security findings
![Security findings](docs/screenshots/06-security-findings.png)

### Code smells
![Code smells](docs/screenshots/07-code-smells.png)

### Reports
![Analysis reports](docs/screenshots/08-reports.png)

## Structure

```text
.gitlab-ci.yml          pipeline lint, tests, build et sécurité
.secrets.baseline       baseline detect-secrets audité (faux positifs de test)
backend/
  config/settings/      base.py, dev.py, test.py, prod.py
  common/               erreurs, pagination, logs JSON, masquage, santé
  accounts/             utilisateurs et authentification
  projects/             projets, fichiers et imports ZIP/Git
  ...                   un dossier par module métier
sandbox/                images des runners de tests isolés
deploy/k8s/             manifestes Kubernetes (phase 9)
frontend/               application React 19 / TanStack Start (Vite)
  src/api/              client typé OpenAPI, hooks React Query
  src/routes/           pages conservées de l'interface
  src/test/             tests Vitest de la couche API
```

Chaque module métier contient `api/`, `services/`, `selectors/`, `tasks.py`,
`tests/` et `migrations/`. Un module n'importe jamais directement les modèles
d'un autre module ; ce point est vérifié par un test d'architecture.

## Sécurité

- Aucun secret dans le code, les images ou les logs. Fournir les secrets par
  variables d'environnement (`.env` local non versionné ; `.env.example` ne
  contient que des placeholders).
- Journalisation JSON avec masquage des secrets connus et détectables.
- Configuration de production stricte (`config.settings.prod`) : clé secrète,
  hôtes, origines CSRF, HTTPS/HSTS.
- Le code importé n'est jamais exécuté par Django. Les tests de projet
  s'exécutent uniquement dans une sandbox Docker jetable, sans réseau, sans
  socket Docker, sans variable d'environnement de l'hôte, avec une racine en
  lecture seule et un utilisateur non privilégié.
- La sortie des tests est masquée (secrets connus et motifs) et bornée avant
  stockage ; les conteneurs portent un label et sont supprimés dans un
  `finally`.
- L'import ZIP/Git et l'analyse statique n'exécutent aucun code du projet ;
  les analyseurs internes n'utilisent que des lectures et des analyseurs de
  syntaxe.
- Semgrep et ESLint s'exécutent uniquement dans la sandbox, sans réseau et avec
  les règles/configuration de l'application ; les configurations et plugins du
  projet sont exclus de l'archive et ignorés.
- L'import SonarQube est en lecture seule et ne lance aucun scanner. Le scanner
  optionnel exécute `sonar-scanner` uniquement dans la sandbox, avec la
  configuration de l'application, et **envoie les sources filtrées au serveur
  SonarQube configuré** : cette sortie est documentée et exposée par
  `source_egress`. Le jeton n'est fourni que par variable d'environnement et
  n'apparaît ni dans les réponses API, ni dans les commandes, ni dans les logs.
- L'import SonarQube utilise HTTPS et la vérification TLS par défaut, refuse
  les redirections et borne le délai et la taille des réponses.
- L'intégration GitLab est en lecture seule : liste blanche d'hôtes, refus des
  redirections, TLS vérifié, pagination/cache/délai bornés et jeton uniquement
  dans l'en-tête `PRIVATE-TOKEN` côté serveur.
- L'assistant IA n'appelle le fournisseur que si sa configuration est complète.
  Les extraits sont bornés et masqués, le fichier entier et les secrets ne sont
  jamais envoyés, les redirections sont refusées, la taille de réponse est
  plafonnée et les réponses sont rendues comme texte brut dans le frontend.
- Les valeurs de secrets détectées ne sont jamais stockées dans les findings,
  les métadonnées d'exécution ou les logs ; seuls des extraits masqués sont
  exposés.
- Chaque projet est isolé par propriétaire ; les ressources d'un autre
  utilisateur répondent `404`.
- Les rapports sont réservés au propriétaire du projet, non mis en cache
  (`no-store`) et protégés par `nosniff` ainsi que, pour le HTML, par une CSP
  sans script. Ils ne sont jamais persistés. Les extraits de secrets restent
  masqués dans les trois formats.
- Côté navigateur, le jeton d'accès n'est gardé qu'en mémoire et le refresh
  token dans `sessionStorage` (portée à l'onglet), sans cookie `httpOnly` :
  l'API renvoie les jetons en JSON et CORS est sans credentials. La rotation
  et la révocation limitent la fenêtre d'exposition ; un XSS pourrait toutefois
  lire le refresh token, ce qui impose une CSP stricte au déploiement.

## Limites connues à ce stade

- La phase 9 (durcissement final) n'est pas terminée. L'assistant IA, le CI/CD
  et les déploiements GitLab sont implémentés mais désactivés par défaut.
- L'intégration GitLab ne déclenche ni ne modifie aucun pipeline ou
  déploiement et nécessite un jeton `read_api` ; les dépôts privés Git en
  import restent volontairement non pris en charge.
- L'assistant IA ne fournit ni streaming ni application automatique de
  correction, et un seul adaptateur `openai_compatible` est disponible.
- La sandbox n'installe aucune dépendance du projet : seuls pytest,
  pytest-cov, Jest et Vitest sont présents dans les images. Un test important
  une bibliothèque tierce (ou `node_modules`) échoue ; `npm`/`pip` ne peuvent
  rien télécharger car le réseau est désactivé. Ajouter un outil impose de
  reconstruire les images.
- La découverte ne lit que le `package.json` racine (pas les workspaces ni les
  `package.json` imbriqués) et au plus 5 000 chemins. Les monorepos et les
  configurations inhabituelles peuvent ne pas être détectés.
- Les tests s'exécutent sans les variables d'environnement de l'hôte et avec
  les fichiers sensibles exclus : les suites qui dépendent de secrets ou de
  services externes échouent, ce qui est le comportement attendu.
- La couverture dépend d'un rapport produit par la suite elle-même (par
  exemple `--cov` dans la configuration pytest) ; elle n'est pas calculée par
  la plateforme.
- La sortie conservée est tronquée et masquée ; les motifs de masquage peuvent
  produire des faux positifs. Le résultat est celui du framework et ne
  constitue pas une preuve de sécurité du code testé.
- Le socket Docker est monté dans le conteneur backend/worker en développement
  pour lancer la sandbox. Un accès au socket équivaut à un accès root à l'hôte :
  ce montage doit être retiré ou médié par un runner dédié en production
  (phase 9).
- Les tests sandbox réels (`-m sandbox`) ne sont pas exécutés par défaut dans
  la suite ; ils nécessitent un démon Docker et les images locales.
- Le tableau de bord recalcule ses agrégats à chaque requête, sans cache ; les
  requêtes sont indexées mais un très grand historique devra être pré-agrégé.
- Les compteurs « courant » et « historique » ne sont pas comparables entre eux :
  le premier décrit l'état des dernières analyses, le second un cumul
  d'observations. Les libellés et le champ `scope` le précisent dans l'API.
- Les rapports ne concernent qu'une analyse terminée et ses findings stockés ;
  il n'existe ni export CSV, ni rapport de tableau de bord, ni historique de
  rapports. Chaque appel produit un instantané à la date de la demande.
- Le PDF est généré en mémoire, sans file d'attente dédiée : un rapport très
  volumineux peut consommer CPU et mémoire du processus backend. Le débit est
  limité par `THROTTLE_REPORT_DOWNLOAD` (120/heure par utilisateur par défaut).
- Les rapports ne sont ni paginés ni signés : le téléchargement exige un jeton
  Bearer dans l'en-tête, donc un lien direct sans authentification renvoie
  `401`.
- Le HTML est volontairement inerte (pas de JavaScript, pas d'assets) ; il ne
  fournit ni tri, ni filtre, ni navigation interactive.
- Le PDF dépend des polices DejaVu de l'image ; la couverture Unicode est celle
  de ces polices. Les glyphes absents sont remplacés par le moteur PDF.
- La mise en page PDF n'est pas certifiée PDF/A et n'a pas été testée avec des
  lecteurs autres que `pdftotext` et ReportLab ; l'impression navigateur du HTML
  n'a pas été testée manuellement.
- Les imports sont synchrones pour ZIP et asynchrones pour Git ; le worker doit
  être redémarré après l'ajout d'une nouvelle tâche Celery.
- L'analyse statique interne est heuristique : pas de résolution de types, de
  flux de données ni de parseur JavaScript complet ; des faux positifs et faux
  négatifs sont attendus.
- Semgrep et ESLint n'utilisent que les règles et la configuration embarquées :
  les règles maison, plugins et dépendances du projet sont volontairement
  ignorés, donc des findings attendus par une équipe peuvent manquer. Les images
  n'installent aucune dépendance du projet.
- L'import SonarQube seul dépend d'une analyse SonarQube préalable, de son
  profil de qualité et de sa fraîcheur. Le scanner optionnel produit sa propre
  analyse mais **envoie le code source filtré au serveur configuré** : un
  secret présent dans un fichier analysé peut y être transmis (les fichiers
  sensibles usuels sont exclus de l'archive, pas les secrets dans le code).
  Aucun paramètre de branche ou de pull request n'est envoyé ; seule la branche
  par défaut est analysée. Les hotspots de sécurité ne sont pas importés
  (`/api/hotspots/search` n'est pas utilisé).
- Le scanner SonarQube a été vérifié avec SonarQube Community
  `26.10.0.133078-community` et le scanner CLI `8.1.0` : une issue JavaScript
  réelle a été importée. Les analyseurs Java et Python n'ont produit aucune
  issue sur les fixtures utilisées ; les résultats dépendent des plugins du
  serveur et, pour Java, des classes compilées. Aucune autre version de
  SonarQube, aucun branchement, aucun hotspot et aucun plugin externe n'ont été
  testés.
- Le scanner exige au moins 1,5 Gio de mémoire (1 Gio échoue au démarrage du
  pont Node.js) et un `/tmp` de 512 Mio ; il télécharge le moteur et les plugins
  depuis le serveur SonarQube à chaque analyse, ce qui allonge la première
  exécution. Un projet très volumineux ou un serveur lent peut atteindre le
  délai de 240 s.
- Une clé de projet erronée n'est pas validée en amont : selon la version,
  l'API peut renvoyer une liste vide sans erreur. Le scanner, lui, crée le
  projet SonarQube s'il n'existe pas (comportement natif du scanner).
- Aucun proxy sortant, certificat client ou configuration d'entreprise n'est
  pris en charge pour l'appel SonarQube ; `SONARQUBE_VERIFY_TLS=false` doit
  rester réservé au développement.
- `SONARQUBE_URL` est configurée par l'opérateur et peut cibler une instance
  interne (SonarQube auto-hébergé) : aucune liste d'autorisation d'hôtes ou
  d'adresses n'est appliquée. Seuls les administrateurs doivent pouvoir
  modifier cette variable.
- Les fichiers importés sont stockés tels quels, y compris d'éventuels secrets
  présents dans le code source ; ils ne sont pas chiffrés au repos à ce stade.
  Ces valeurs ne sont ni recopiées dans les findings ni journalisées.
- Les analyseurs s'exécutent dans le worker sans limite CPU/mémoire par
  exécution ; les limites d'import (taille, nombre de fichiers) bornent l'entrée
  mais un projet volumineux peut consommer les ressources du worker.
- La vérification DNS et le clonage Git sont deux résolutions distinctes : une
  attaque de rebinding DNS reste théoriquement possible. Un proxy sortant
  épinglé est recommandé en production.
- La limite de taille du clone Git est contrôlée après le clonage (le délai et
  la limite par fichier limitent déjà l'exposition disque).
- L'import ZIP/Git s'exécute dans le conteneur backend/worker, hors sandbox de
  tests ; le code n'y est jamais importé ni exécuté.
- Aucun certificat ni proxy d'entreprise n'est configuré par défaut.

## Vérifications exécutées (2026-10-24)

Sur PostgreSQL, dans le conteneur backend :

- `black --check .` : OK
- `ruff check .` : OK
- `python manage.py check` : OK
- `python manage.py makemigrations --check --dry-run` : aucune migration manquante
- `python manage.py spectacular --file /tmp/schema-check.yml --validate` :
  schéma valide (27 chemins, aucun avertissement)
- `docker compose config -q` : OK
- `pytest -q` : **476 tests passés, 9 ignorés** (PostgreSQL) ; les 9 ignorés
  sont les tests sandbox réels, exécutés séparément.
- Tests sandbox réels avec `RUN_SANDBOX_TESTS=1` et `SANDBOX_ENABLED=true` :
  **9 passés en 16,11 s** — pytest (succès, échec, couverture, délai, aucun
  test), Jest, Vitest, framework absent, permissions/réseau/secrets/cgroups,
  nettoyage, et chaîne API → tâche Celery → Docker.
- Smoke test asynchrone réel, sans Celery eager : utilisateur, projet et deux
  fichiers créés, `POST` via DRF `APIClient` → `202`, tâche consommée par le
  worker Redis, exécution `completed` en 853 ms, 2 tests (1 réussi, 1 échoué),
  `error_code = tests_failed`, 0 conteneur restant (filtre sur le label), puis
  utilisateur et exécution supprimés (0 ligne). Cette vérification est interne
  au conteneur backend et n'utilise pas le serveur HTTP externe.
- Migrations `analysis.0001_initial`, `findings.0001_initial`,
  `findings.0002_findingfavorite`,
  `projects.0002_project_sonarqube_project_key` et `testing.0001_initial`
  appliquées sur la base de développement (`showmigrations testing` : `[X]`).
- Worker Celery redémarré : `analysis.run_project`, `projects.import_git` et
  `testing.run_project_tests` enregistrés (`celery -A config inspect
  registered`).
- Test HTTP réel (phase 2) : inscription `201`, connexion `200`, import ZIP
  `201` (2 fichiers), liste des fichiers `200`, suppression `204`.
- Test HTTP réel Git/Celery (phase 2) : import de `octocat/Spoon-Knife` `202`,
  puis `completed` avec 3 fichiers (`README.md`, `index.html`, `styles.css`).
- Test HTTP réel de bout en bout (phase 3) : import ZIP de 4 fichiers `201`,
  création d'analyse `202`, exécution `completed` en 76 ms, 11 findings produits
  par les quatre analyseurs, filtres de sévérité `200`, filtre invalide `400`,
  isolation inter-utilisateurs `404`.
- Test HTTP réel du tableau de bord (phase 4), sur deux projets et cinq
  exécutions (3 terminées, 1 échouée, 1 active) : courant `5` findings,
  historique `7`, tendance `3` exécutions / `7` findings, delta projet `+1`
  marqué comparable, timeline de `2` analyses, historique filtré `4`
  exécutions avec pagination, favori ajouté puis filtré (`1`), retiré puis
  filtré (`0`), isolation d'un autre utilisateur (`0` projet, `404` sur le
  projet). Les données de test ont été supprimées après vérification.
- Correction du contrat d'erreur : un `Http404` levé par DRF renvoie désormais
  `error.code = "not_found"` au lieu de `"api_error"` ; un test unitaire couvre
  ce cas.
- Vérification des secrets sur ce test : la clé AWS factice et le secret
  d'exemple sont absents des réponses API, des findings en base, des
  métadonnées d'exécution et des logs backend/worker (`grep` : 0 occurrence).
  Les deux findings de type secret exposent un extrait masqué.
- Test HTTP réel de l'import SonarQube (phase 5) : instance SonarQube simulée
  par un serveur HTTP local (aucune instance réelle ni scanner), avec un jeton
  factice passé uniquement par variable d'environnement. Import ZIP d'un
  fichier `app.py` (`201`), définition de `sonarqube_project_key` par `PATCH`
  (`200`), capabilities avec Sonar `enabled`/`available`, un seul appel `GET`
  `/api/issues/search` avec `componentKeys`, `resolved=false` et Basic auth,
  analyse `completed`, 1 finding Sonar importé (sévérité `critical`), 1 finding
  interne, `files_scanned: 1`, jeton absent des réponses capabilities, du
  détail d'analyse et des findings. Sortie : `PASS sonarqube smoke` avec
  `sonar_findings: 1`, `critical: 1`, `stub_calls: 1`, `token_absent: true`.
  Les données et le conteneur de test ont été supprimés après vérification
  (`accounts_user` et `projects_project` : 0 ligne).
- Phase 6, tests et image : **36 tests** dans `reports/tests` (générateur,
  isolation par exécution, limites dynamiques, contrat JSON, en-têtes,
  échappement HTML, PDF, `404`, `409`, `500`, masquage des secrets). L'image
  reconstruite contient `reportlab 5.1.0` et les trois fichiers TTF DejaVu
  (`DejaVuSans.ttf`, `DejaVuSans-Bold.ttf`, `DejaVuSansMono.ttf`). Aucune
  migration ajoutée : le module `reports` ne persiste aucun modèle.
- Test HTTP réel des rapports (phase 6), avec deux utilisateurs et le serveur
  HTTP : import ZIP de 2 fichiers `201`, analyse `completed` en 38 ms avec
  8 findings, JSON `200` (8 findings, 19 limites), HTML `200` (19 375 octets,
  `<script>` échappé, CSP et `no-store` actifs), PDF `200` (71 040 octets,
  `%PDF-`/`%%EOF`, `pdftotext` retrouve « Findings (8) » et « Limites de
  l'analyse » avec accents), autre utilisateur `404 not_found`, analyse
  `pending` `409 report_not_ready`, 0 occurrence de la clé factice dans les
  réponses et les logs. Données de test supprimées : 0 utilisateur et 0 projet
  de smoke restants.

### Complément analyseurs externes et scanner SonarQube (2026-10-25)

Commandes réellement exécutées dans le conteneur backend, sur PostgreSQL, avec
`DJANGO_SETTINGS_MODULE=config.settings.test` :

- `pytest -q` : **530 passés, 14 ignorés** en 55,54 s (les 14 ignorés sont les
  tests sandbox réels, exécutés séparément).
- `ruff check .` : OK ; `black --check .` : 208 fichiers inchangés ;
  `python manage.py check` : 0 problème.
- `spectacular --validate` : exit 0, **28 chemins**, aucun avertissement.
- Tests sandbox réels avec `RUN_SANDBOX_TESTS=1`, `SANDBOX_ENABLED=true`,
  `SEMGREP_ENABLED=true`, `ESLINT_ENABLED=true` : **14 passés en 40,50 s**.

Projet hostile réel (test sandbox) : fichiers `.semgrep.yml`, `eslint.config.js`
avec code actif, `.eslintrc`, `package.json` avec `postinstall` et
`sonar-project.properties` piégé. Résultat : Semgrep signale `eval` et
`os.system` malgré le commentaire `nosemgrep`, ESLint signale `no-eval`
malgré `.eslintrc`/`package.json`, aucune sentinelle n'apparaît dans les
findings, avertissements ou statuts, et aucun conteneur ne reste après
l'exécution. Le test vérifie aussi le délai réel, la troncature d'une sortie de
2 Mo et l'image manquante.

Banc d'essai réel du scanner, SonarQube Community
`26.10.0.133078-community` démarré par le profil Compose, PostgreSQL dédié,
mot de passe admin changé par `sonarqube-init`, jeton créé par l'API puis
révoqué :

- `sonarqube-init` : mot de passe administrateur configuré ; politique
  (12 caractères, minuscule, majuscule, chiffre) vérifiée.
- Projet de test avec `app.py`, `App.java`, `app.js` et un
  `sonar-project.properties` piégé (`sonar.projectKey=evil-project`), analyse
  complète via `execute_analysis_run`.
- Scanner : `status=completed`, `exit_code=0`, `timed_out=false`, 53,4 s,
  `sandboxed=true`, `source_egress=true`, aucune source dans les logs.
- SonarQube : projet attendu créé (`1`), projet `evil-project` absent (`0`),
  quality gate `SUCCESS`, mesures `ncloc=11`, `vulnerabilities=1`, une issue
  `javascript:S1523`.
- Import : `status=completed`, **1 finding SonarQube** importé, 5 findings au
  total ; jeton absent des statuts, avertissements et findings.
- Nettoyage : `0` conteneur portant le label d'analyse, suppression du projet
  SonarQube `204`, révocation du jeton `204`, conteneurs et volumes du profil
  supprimés après vérification.
- Limites vérifiées par essais réels : 1 Gio de mémoire → le pont Node.js ne
  démarre pas ; 1,5 Gio → scanner `exit 0` ; 512 Mio de `/tmp` et 256 PIDs
  suffisent pour cette fixture. Le tas Node est borné à 512 Mio.

Frontend après les changements : `tsc --noEmit` OK, ESLint **0 erreur**
(10 avertissements `react-refresh` préexistants), Vitest **27 tests passés**,
build Nitro OK.

`docker compose --profile sonarqube --env-file .env.example config -q` : OK
(contenu du fichier jamais affiché).

### Trivy sur les images (2026-10-25)

Scan réel avec `aquasec/trivy:0.76.1`, base de vulnérabilités mise à jour et
téléchargée le 2026-10-25, options `image --scanners vuln
--severity HIGH,CRITICAL`. Les images scannées sont celles utilisées par
Compose (backend, worker, frontend, sandboxes) et les images de service.
L'image frontend a été reconstruite après `npm ci` depuis le lockfile courant
(`vite 8.1.6`, `zod 4.6.7`) : l'ancienne image contenait encore `vite 8.1.5`
et `zod 3.25.76`, et les findings correspondants ont disparu après
reconstruction.

| Image | HIGH | CRITICAL | Détail principal |
| --- | ---: | ---: | --- |
| `codepulseai-dev-backend:latest` | 53 | 0 | 53 paquets OS Debian, aucun correctif distribué |
| `codepulseai-dev-worker:latest` | 53 | 0 | identique au backend |
| `codepulseai-dev-frontend:latest` | 113 | 6 | 119 entrées de paquets langage ; 118 avec correctif ; 6 critiques = Go stdlib dans les binaires `esbuild` (CVE-2024-24790, CVE-2025-68121) ; 1 HIGH sans correctif (`http-cache-semantics`) |
| `codepulseai/test-python:local` | 44 | 0 | paquets OS Debian, aucun correctif distribué |
| `codepulseai/test-node:local` | 67 | 4 | 57 entrées OS (56 HIGH, 1 CRITICAL `zlib1g` sans correctif) + 14 entrées langage (11 HIGH, 3 CRITICAL `tinypool` ×2 et `vitest` ×1, correctifs disponibles ; `http-cache-semantics` HIGH sans correctif) |
| `codepulseai/sonar-scanner:local` | 113 | 0 | OS Amazon Linux 2023 uniquement, correctifs disponibles ; JAR Java non analysés |
| `sonarqube:26.10.0.133078-community` | 0 | 0 | scan OS uniquement (Ubuntu 24.04) ; JAR Java non analysés |
| `postgres:16-alpine` | 25 | 1 | binaire Go `gosu` (stdlib v1.24.6), correctifs disponibles |
| `redis:7-alpine` | 0 | 0 | aucun HIGH/CRITICAL |
| `curlimages/curl:8.16.0` | 25 | 2 | OpenSSL/libssh2 Alpine, correctifs disponibles |

L'analyse des JAR Java de `sonar-scanner` et `sonarqube` n'a pas pu être
réalisée : le téléchargement de la Java DB Trivy a échoué depuis
`mirror.gcr.io` (`unexpected EOF`) puis `ghcr.io` (`PROTOCOL_ERROR`). Ces deux
images ont donc été scannées avec `--pkg-types os`, ce qui limite le résultat
aux paquets du système : `sonar-scanner` expose 113 HIGH Amazon Linux
corrigeables, `sonarqube` n'expose aucun HIGH/CRITICAL OS. Ces scans ne
permettent pas de conclure sur leurs bibliothèques Java. Ces résultats ne
constituent pas une validation de sécurité : les paquets Debian sans
correctif, les CVE des outils de développement frontend et les images de base
restent à traiter en phase 9.

### Partie B — frontend et smoke E2E (2026-10-25)

Commandes réellement exécutées :

- `npx tsc --noEmit` : OK
- `npm run lint` : 0 erreur, 10 avertissements `react-refresh` préexistants
  (exports multiples dans des fichiers UI)
- `npx vitest run` : **27 tests passés** sur 4 fichiers
- `npm run build` : OK (client, SSR et Nitro/Cloudflare)
- `pytest -q` : **480 passés, 9 ignorés** en 34,53 s
- `ruff check .` : OK ; `black --check .` : 203 fichiers inchangés ;
  `python manage.py check` : OK
- `spectacular --validate` : schéma valide, **28 chemins** ;
  `docker compose config -q` : OK

Parcours navigateur réel (Chrome contrôlé, backend et frontend Compose) :

- Inscription et connexion, import ZIP `201` (3 fichiers), analyse `202` puis
  `completed`, **15 findings**, dashboard (métriques et timeline), favori
  (`200`) puis filtre favoris (`1`), page Security (9 findings ; Medium +
  favoris → 0).
- Rapports avec Bearer : JSON 13 746 octets, HTML 24 836 octets contenant les
  limites, PDF 73 496 octets commençant par `%PDF` ; noms de fichiers issus de
  `Content-Disposition` (`rapport-e2e-projet-436b1984.*`), en-tête CORS
  `access-control-expose-headers: Content-Disposition` vérifié par `curl`.
- Refresh invalide → `401` → redirection `/login`, puis reconnexion réussie.
- Testing sur un second projet (pytest détecté) : `POST` `202`, polling,
  `completed` **2/2 réussis**, exit code 0, 1,1 s, sortie `2 passed` affichée,
  sandbox active. Un clic instrumenté a produit **1 clic et 1 POST** ; les
  exécutions supplémentaires observées pendant l'automatisation n'ont pas été
  reproduites.
- Copie de connexion vérifiée après redémarrage du service frontend :
  « You stay signed in for this browser tab. » (le serveur Vite servait encore
  l'ancien module avant ce redémarrage).
- Nettoyage : utilisateur E2E et deux projets supprimés ; contrôles après
  suppression : `0` utilisateur, `0` projet, `0` test run, `0` finding
  résiduel ; fixtures `.tmp` supprimées.

### Étapes 1 à 4 — analyseurs, GitLab et assistant (2026-10-25)

Commandes réellement exécutées dans les conteneurs de développement, code
monté, avec PostgreSQL et Redis réels :

- Backend : `DJANGO_SETTINGS_MODULE=config.settings.test pytest -q` →
  **597 passés, 14 ignorés** en 105,35 s (après le correctif `User-Agent` et
  modèle). Les 14 ignorés sont les tests sandbox
  réels (`RUN_SANDBOX_TESTS=1`), exécutés séparément lors de l'étape 1 (14
  passés, voir la section précédente). Sans la variable `DJANGO_SETTINGS_MODULE`
  ni `--ds`, le conteneur hérite de `config.settings.dev` : les tests de comptes
  ne sont alors pas représentatifs. La CI fixe `config.settings.test`.
- `ruff check .` : OK ; `black --check .` : 246 fichiers inchangés.
- `spectacular --validate` : code 0, **39 chemins**, dont les 6 endpoints
  assistant et les 5 endpoints GitLab.
- Frontend : `tsc --noEmit` OK ; `npm run lint` 0 erreur et 10 avertissements
  `react-refresh` préexistants ; `vitest run` **35 tests / 5 fichiers** ;
  `npm run build` OK (client, SSR et Nitro).
- `trivy fs` : code 0, 0 vulnérabilité HIGH/CRITICAL et 0 misconfiguration sur
  les cinq Dockerfiles ; les images sont détaillées ci-dessus.
- `detect-secrets` : `hook_status=0` sur les fichiers suivis et non suivis. Le
  baseline a été mis à jour pour le décalage des numéros de ligne ; les
  fixtures de test sont marquées `pragma: allowlist secret`.

Étape 1 — sélection des analyseurs : les tests backend couvrent le champ
`analyzers` (validation, refus des analyseurs inconnus, exécution des seuls
analyseurs demandés) et le frontend transmet la sélection. Les tests sandbox
réels Semgrep/ESLint/scanner SonarQube ont été exécutés séparément et sont
décrits dans la section précédente.

Étapes 2 et 3 — GitLab en lecture seule : les tests utilisent un faux serveur
GitLab local (pipelines, jobs, environnements, déploiements, erreurs, délais,
pagination et isolation propriétaire) ; aucune instance GitLab réelle n'a été
interrogée. Dans le navigateur, le dashboard et la sidebar affichent l'état
réel `Off` de GitLab et « CI/CD désactivé par défaut ».

Étape 4 — assistant : vérification HTTP réelle avec un serveur
OpenAI-compatible factice local et un serveur Django temporaire configuré :

- `GET /api/assistant/status/` → `200`, `configured=true`,
  `provider=openai_compatible`, modèle `fake-assistant-model`.
- Les quatre actions `explain`, `fix`, `snippet` et `ask` → `201`, réponse
  issue du serveur factice, `provider` et `model` persistés, extrait limité aux
  lignes 1-3 pour `snippet`, `finding_id` conservé pour `explain`/`fix`.
- `GET .../assistant/messages/` → `200`, **4 messages**, limite 50, aucun
  contenu simulé ; la clé factice n'apparaît ni dans les réponses ni dans les
  logs.
- Serveur temporaire avec `ASSISTANT_ENABLED=false` : statut `200`
  (`enabled=false`, `reason=disabled`) et action → `503
  assistant_not_configured`.
- Isolation : un second utilisateur obtient `404` sur l'historique du projet.
- Fournisseur réel Groq (diagnostic du 2026-10-25) : sans `User-Agent`
  explicite, `/models` renvoie `403` Cloudflare « error 1010 » (blocage de
  signature, pas un refus de clé) ; avec
  `User-Agent: CodePulseAI/<version>`, `/models` renvoie `200` et 11 modèles.
  Le modèle configuré `llama-3.3-70b-versatile` renvoie `404 model_not_found`
  (absent de la liste accessible) ; les modèles `openai/gpt-oss-20b` et
  `openai/gpt-oss-120b` répondent réellement (`200`, contenu non vide) avec
  `max_tokens=700`. Le `.env` local doit être mis à jour avec un modèle
  disponible puis le backend recréé ; aucun secret n'a été affiché et le
  contenu applicatif a été vérifié avec le serveur factice.
- Navigateur après redémarrage du serveur Vite (l'ancien module était encore
  servi) : dashboard « AI Assistant configuré — ouvrir », sidebar `On`,
  `/assistant` affiche le statut configuré, le fournisseur, le modèle, l'URL de
  base, les formulaires et un historique vide `0 / 50`. L'état `Off` n'a pas
  été observé en navigateur (le serveur temporaire désactivé n'était pas publié
  sur l'hôte) ; il est couvert par les tests de rendu et la réponse `503`.

Nettoyage : deux utilisateurs temporaires, leur projet, l'analyse et les
4 messages ont été supprimés (contrôles : `0` message assistant, `0`
utilisateur de test) ; les serveurs temporaires ont été arrêtés et les fichiers
`/tmp`/`.tmp` de vérification supprimés.

Non vérifié à ce stade : exécution de la pipeline GitLab CI sur une instance
GitLab (le YAML et son schéma ont été validés localement, ainsi que les
commandes équivalentes ; voir la section Intégration continue), lecture réelle
de pipelines et déploiements sur une instance GitLab (tests avec faux serveur
uniquement), dépôts Git privés (volontairement non pris en charge), autres
versions de SonarQube que `26.10.0.133078-community`, import d'issues
Java/Python réelles (seule une issue JavaScript a été importée), branches,
pull requests et hotspots SonarQube, scanner sur un projet volumineux ou proche
du délai de 240 s, comportement du serveur SonarQube après réception des
sources (rétention et suppression côté serveur), résistance de la sandbox à des
tentatives d'évasion non couvertes par les tests (seules les propriétés listées
sont vérifiées), comportement sous charge aux limites de fichiers/octets,
exécution derrière un runner isolé sans socket Docker, rendu PDF de rapports
volumineux (plafonnés à 500 findings), conformité PDF/A, accessibilité et
impression navigateur des rapports, couverture Unicode au-delà des polices
DejaVu, téléchargements concurrents, import Git via l'interface navigateur
(l'import ZIP a été validé en E2E ; l'import Git reste vérifié côté backend),
déploiement de production du frontend (build Cloudflare ; Compose utilise le
serveur de développement), comportement réel en cas de XSS vis-à-vis du
refresh token en `sessionStorage`, assistant via l'API et l'interface avec un
fournisseur réel après mise à jour de `.env` (l'adaptateur a été validé par des
appels Groq réels ; streaming et application automatique de correctifs non
implémentés), état `Off` de l'assistant en navigateur, Kubernetes et
durcissement final (phase 9). Les résultats Trivy sur les images sont reportés
ci-dessus ;
l'analyse des JAR Java de `sonar-scanner` et `sonarqube` n'a pas pu être
réalisée (Java DB Trivy non téléchargeable), et les CVE sans version corrigée
disponible dans les distributions de base ne peuvent pas être corrigées par
une simple mise à jour de paquet et restent à traiter en phase 9.

## Licence

À définir par le propriétaire du projet.
