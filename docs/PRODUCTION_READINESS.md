# Préparation à la production (hors CD)

Cette fiche décrit uniquement la configuration, les ports, les contrôles de
santé, les images et les services du profil Compose `docker-compose.prod.yml`.
Elle ne configure ni ne décrit de déploiement.

## Variables d'environnement requises

À fournir dans `.env` ou dans l'environnement Compose, sans commiter de valeurs
secrètes :

| Variable | Utilisation |
| --- | --- |
| `DJANGO_SECRET_KEY` | Clé Django aléatoire, au moins 50 caractères |
| `DJANGO_ALLOWED_HOSTS` | Liste explicite des noms d'hôtes servis par Django |
| `DJANGO_CSRF_TRUSTED_ORIGINS` | Origines HTTPS autorisées pour les requêtes CSRF |
| `DJANGO_SECURE_SSL_REDIRECT` | Choix explicite de redirection HTTP vers HTTPS |
| `CORS_ALLOWED_ORIGINS` | Origines du frontend autorisées par l'API |
| `POSTGRES_PASSWORD` | Mot de passe PostgreSQL |
| `VITE_API_URL` | URL publique de l'API, intégrée au frontend au build |

`POSTGRES_DB`, `POSTGRES_USER`, `DB_HOST`, `DB_PORT`, `REDIS_URL`,
`CELERY_BROKER_URL` et `CELERY_RESULT_BACKEND` sont définies par les valeurs
Compose locales du profil. `DJANGO_SETTINGS_MODULE` vaut
`config.settings.prod`, `DJANGO_DEBUG` vaut `false`, la documentation API est
désactivée et la sandbox est désactivée dans ce profil.

Le profil local utilise `DJANGO_SECURE_SSL_REDIRECT=false`, car ses ports sont
HTTP. Pour un environnement HTTPS, définir explicitement cette variable à
`true`. `DJANGO_HSTS_SECONDS` vaut par défaut `31536000`. `TRUST_X_FORWARDED_PROTO`
reste `false` par défaut; le passer à `true` uniquement derrière un proxy TLS qui
remplace lui-même l'en-tête `X-Forwarded-Proto`. La configuration de
`VITE_API_URL` doit correspondre à l'URL de l'API joignable par le navigateur.

Variables facultatives d'intégration :

- `GITHUB_ACTIONS_ENABLED` (activé par défaut) et `GITHUB_TOKEN` pour lire les
  dépôts privés; le jeton n'est pas requis pour les dépôts publics.
- `ASSISTANT_ENABLED`, `ASSISTANT_BASE_URL`, `ASSISTANT_MODEL` et
  `ASSISTANT_API_KEY` pour un fournisseur compatible OpenAI. Sans configuration
  complète, l'assistant signale qu'il attend une configuration.

Exemple Groq à vérifier selon les modèles et quotas autorisés sur le compte :
`ASSISTANT_PROVIDER=openai_compatible`,
`ASSISTANT_BASE_URL=https://api.groq.com/openai/v1` et
`ASSISTANT_MODEL=openai/gpt-oss-120b`. Garder la clé API uniquement dans le
gestionnaire de secrets ou le `.env` non versionné.

La liste complète et commentée des réglages se trouve dans [.env.example](../.env.example).

## Ports

| Service | Port du conteneur | Port publié par Compose |
| --- | ---: | --- |
| Frontend | 8080 | `127.0.0.1:5174` |
| Backend API | 8000 | `127.0.0.1:8001` |
| PostgreSQL | 5432 | Aucun port hôte |
| Redis | 6379 | Aucun port hôte |
| Worker Celery | — | Aucun port hôte |

Les ports publiés sont liés à la boucle locale dans la configuration Compose
présente.

## Healthchecks

| Service | Vérification |
| --- | --- |
| PostgreSQL | `pg_isready` avec la base et l'utilisateur configurés |
| Redis | `redis-cli ping` |
| Backend | `GET /api/health/live/`; accepte 200 ou la redirection HTTPS 301 |
| Worker | `celery inspect ping` |
| Frontend | Requête HTTP locale sur `/login` |

L'endpoint backend `/api/health/ready/` rapporte aussi PostgreSQL, Redis et
l'état de la sandbox lorsqu'elle est activée.

## Images produites

| Image | Étape de construction |
| --- | --- |
| Backend Django/Gunicorn | `backend/Dockerfile`, cible `runtime` |
| Worker Celery | `backend/Dockerfile`, cible `runtime` |
| Frontend | `frontend/Dockerfile`, cible `runtime` |
| PostgreSQL | `postgres:16.16-alpine3.24` |
| Redis | `redis:7.4.12-alpine3.22` |

Les images sandbox pytest et Node sont réservées au profil local et ne sont pas
utilisées par le profil Compose de production.

## Services nécessaires

PostgreSQL, Redis, backend Django, worker Celery et frontend.
