# Rapport d'avancement — CodePulse AI

Date : 13 décembre 2026

Branche : `feat/full-activation`

## Fonctionnalités en place

- L'application locale utilise PostgreSQL, Redis, Django, Celery et le frontend.
- Les images pytest, Jest/Vitest, Semgrep et ESLint sont construites et
  l'exécution de tests de projet se fait dans des conteneurs sandbox isolés.
- Les pages CI/CD et Deployments lisent les workflows, exécutions et données de
  déploiement GitHub Actions. Elles n'exécutent pas de workflow et ne déploient
  rien. Le code d'intégration GitLab existant reste présent.
- L'état API présente la disponibilité de PostgreSQL, Redis et de la sandbox.
- Les images backend/frontend sont multi-stage, utilisent un utilisateur non
  administrateur, et ont des healthchecks. L'overlay Compose de production
  reçoit les hôtes, origines et URL d'API via l'environnement.

## Vérifications observées

| Contrôle | Résultat |
| --- | --- |
| Ruff backend | Réussi |
| Tests backend locaux avec paramètres CI | 602 réussis, 15 ignorés |
| Tests frontend | 36 réussis |
| Lint frontend et build | Réussis |
| Intégrations sandbox réelles en CI | 13 réussies, 1 ignorée (image Sonar facultative absente) |
| Smoke test local des runners pytest, Jest et Vitest via Celery | 3/3 exécutés, chacun avec 1 test réussi; compte et projets jetables supprimés |
| GitHub Actions en lecture seule sur le dépôt public CodePulse | 16 exécutions lues; API Deployments vide (aucun historique à afficher) |
| CI GitHub Actions, run [49112427806](https://github.com/yosrakaroui/CodePulse/actions/runs/49112427806), commit `4c599f3` | 9 jobs réussis |
| Configuration Compose locale et production-like | `config -q` réussi |
| Redémarrage depuis zéro | `docker compose down -v` puis `up -d --build`; nouvelles bases PostgreSQL/Redis saines |
| Conteneurs locaux | Backend, worker, frontend, PostgreSQL et Redis sains |
| API `/api/health/ready/` | PostgreSQL, Redis et sandbox : `ok` |
| Frontend `http://localhost:5174` | HTTP 200 |

Le profil production-like a aussi été démarré localement sans supprimer les
volumes. Les cinq services étaient sains, le frontend `/login` et l'API
`/api/health/live/` répondaient HTTP 200, avec `DEBUG=false`, documentation API
désactivée et sandbox désactivée comme prévu dans ce profil. Le healthcheck du
backend accepte aussi la réponse HTTP 301 de la redirection HTTPS; il ne suit
pas cette redirection vers un port TLS absent du conteneur.

Le profil de développement a ensuite été réactivé. La réponse actuelle de
`/api/health/ready/` confirme PostgreSQL, Redis et la sandbox à `ok`; les cinq
services Compose sont sains.

La validation visuelle de chaque page et l'absence d'erreurs de console n'ont
pas été confirmées. Le contrôle du navigateur a échoué avec une erreur d'accès
Windows; les réponses HTTP et les tests automatisés ne prouvent pas ces deux
points.

## Assistant IA : configuration utilisateur requise

Le code de l'intégration compatible OpenAI est présent et l'interface explique
quand le fournisseur n'est pas configuré. Dans l'instance locale observée,
`ASSISTANT_ENABLED=false` et aucune URL, aucun modèle ni aucune clé ne sont
configurés. L'assistant ne peut donc pas encore produire de réponses réelles.
Pour l'activer, renseigner dans le fichier `.env` local `ASSISTANT_ENABLED=true`,
`ASSISTANT_PROVIDER=openai_compatible`, `ASSISTANT_BASE_URL`, `ASSISTANT_MODEL`
et la clé `ASSISTANT_API_KEY` requise par le fournisseur. Ne pas envoyer la clé
dans le dépôt ni dans cette conversation.

Exemple Groq à vérifier selon les modèles et quotas du compte :
`ASSISTANT_BASE_URL=https://api.groq.com/openai/v1` et
`ASSISTANT_MODEL=openai/gpt-oss-120b`.

Pour lire des dépôts GitHub privés, fournir aussi un jeton fine-grained limité
aux permissions `Actions: read-only` et `Deployments: read`. Les dépôts publics
ne nécessitent pas ce jeton.

## Démarrer le projet

Depuis la racine du dépôt dans PowerShell :

```powershell
docker compose up -d --build
docker compose ps
```

Frontend : `http://localhost:5174`

API : `http://localhost:8001/api/health/ready/`

Construire les images sandbox après une modification de leurs sources :

```powershell
.\scripts\build-sandbox-images.ps1
```

Ne pas supprimer les volumes PostgreSQL ou Redis pour redémarrer l'application.
Le test depuis zéro ci-dessus a supprimé les anciens volumes locaux et leurs
données; l'instance actuelle utilise les nouveaux volumes vides.

## Fichiers principaux

- `.github/workflows/ci.yml` : tests backend/frontend, audit dépendances/secrets,
  tests sandbox, build et scan des images sans publication.
- `backend/integrations/` et `frontend/src/` : lecture GitHub Actions pour les
  pages CI/CD et Deployments.
- `backend/testing/`, `sandbox/` et `scripts/build-sandbox-images.*` : exécution
  sandbox et construction des images de test.
- `docker-compose.yml`, `docker-compose.prod.yml`, `.env.example` et les
  Dockerfiles : configuration locale et profil production-like.
- `docs/AUDIT.md` : état initial et plan d'audit.
- `docs/PRODUCTION_READINESS.md` : variables, ports, healthchecks, images et
  services présents.

## Laissé volontairement à l'utilisateur

- Fournir et configurer les paramètres/secret d'un fournisseur LLM pour obtenir
  des réponses réelles de l'assistant IA.
- Fournir un jeton GitHub en lecture seule si des dépôts privés sont utilisés.
- Aucune cible ni historique de déploiement GitHub n'existe actuellement sur le
  dépôt CodePulse; la page Deployments affiche un état vide honnête et permet de
  filtrer les environnements lorsqu'ils sont présents. Elle ne crée ni cible ni
  déploiement.
- Vérifier visuellement chaque page et la console du navigateur.
- Toute CD, publication d'image et configuration d'hébergement; aucun workflow
  de déploiement, Infrastructure as Code, réglage AWS ou commande AWS/Terraform
  n'a été ajouté ou exécuté.
