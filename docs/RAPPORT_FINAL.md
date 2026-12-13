# Rapport final — CodePulse AI

Date : 13 décembre 2026
Branche : `feat/full-activation`

## Résultat

La plateforme locale fonctionne avec PostgreSQL, Redis, Django, Celery et le
frontend. La readiness API rapporte PostgreSQL, Redis et la sandbox à `ok`.
Les images sandbox pytest et Node sont disponibles localement. L'analyse
Semgrep et ESLint s'exécute aussi dans ces conteneurs isolés.

Les pages CI/CD et Deployments lisent les workflows, exécutions et historiques
de déploiement de GitHub Actions. Elles ne déclenchent aucune exécution et ne
déploient rien. Le code d'intégration GitLab existant est conservé.

L'assistant IA affiche maintenant l'état « Setup » tant qu'il n'a pas de
fournisseur configuré. Il ne peut pas produire de réponses réelles sans URL de
fournisseur, nom de modèle et, pour un fournisseur hébergé, clé API. Aucune clé
n'a été créée ni ajoutée au dépôt.

## Fichiers et changements principaux

- `.github/workflows/ci.yml` exécute les contrôles backend et frontend, l'audit
  des dépendances et des secrets, les tests sandbox et la construction/analyse
  des images. Les images ne sont pas publiées.
- `backend/integrations/` et `frontend/src/` relient les pages CI/CD et
  Deployments aux API GitHub en lecture seule.
- `backend/testing/` vérifie la disponibilité des images par le worker Celery,
  qui possède seul l'accès au socket Docker dans le profil local.
- `scripts/build-sandbox-images.ps1` et
  `scripts/build-sandbox-images.sh` construisent les images de sandbox.
- `.gitattributes` force LF pour les scripts shell. Cela corrige l'erreur Linux
  qui empêchait le point d'entrée sandbox CRLF de s'exécuter.
- `docker-compose.yml` active la sandbox locale, Semgrep et ESLint. Le profil
  `docker-compose.prod.yml` désactive la sandbox et retire le socket Docker.
- `backend/Dockerfile`, `frontend/Dockerfile` et les réglages production
  préparent les images applicatives, les fichiers statiques et les healthchecks.
- `docs/AUDIT.md` et `docs/PRODUCTION_READINESS.md` consignent l'état et les
  contrôles de préparation.

## Contrôles effectués

| Contrôle | Résultat |
| --- | --- |
| Ruff backend | Réussi |
| Tests backend dans l'environnement équivalent à la CI | 600 réussis, 15 ignorés |
| Tests frontend | 36 réussis |
| Lint frontend | Réussi |
| Build frontend | Réussi |
| Tests d'intégration sandbox pytest, Jest/Vitest, Semgrep et ESLint | 13 réussis, 1 ignoré |
| Image sandbox SonarQube | Ignorée, image facultative non construite |
| Configuration Compose locale + production-like | Valide avec `config -q` |
| Services Compose locaux | Backend, worker, frontend, PostgreSQL et Redis sains |
| `/api/health/ready/` | PostgreSQL, Redis et sandbox à `ok` |
| HTTP frontend `localhost:5174` | 200 |

Les tests sandbox ont révélé des fins de ligne Windows dans les scripts shell
des images. Après leur normalisation en LF et la reconstruction des images,
les scénarios réels ont réussi.

La vérification visuelle interactive de chaque page et l'absence d'erreur dans
la console du navigateur restent à faire. La CI GitHub distante doit encore
terminer après le push ; son statut final sera indiqué séparément.

## Lancement local

Depuis la racine du dépôt, dans PowerShell :

```powershell
docker compose up -d --build
docker compose ps
```

Construire les images de sandbox après un changement de leurs Dockerfiles ou
scripts :

```powershell
.\scripts\build-sandbox-images.ps1
```

Adresses locales : frontend `http://localhost:5174`, API `http://localhost:8001`.
Ne pas supprimer les volumes PostgreSQL ou Redis pour redémarrer l'application.

## Configuration utilisateur requise

- **Assistant IA** : définir `ASSISTANT_ENABLED=true`,
  `ASSISTANT_PROVIDER=openai_compatible`, `ASSISTANT_BASE_URL` et
  `ASSISTANT_MODEL` dans `.env`. Une API hébergée demandera aussi
  `ASSISTANT_API_KEY`. Un serveur compatible local (par exemple Ollama) peut
  fonctionner sans clé si son endpoint et son modèle sont configurés.
- **Dépôts GitHub privés** : créer côté GitHub un jeton fine-grained limité à
  `Actions: read-only` et `Deployments: read`, puis le définir comme
  `GITHUB_TOKEN` dans `.env`. Les dépôts publics sont consultables sans jeton,
  sous réserve des limites de l'API GitHub.
- Les secrets de production tels que `DJANGO_SECRET_KEY`, les identifiants
  PostgreSQL/Redis, les hôtes autorisés et les origines HTTPS devront être
  fournis dans l'environnement de production, sans être committés.

## Laissé pour la CD

- Tout workflow de déploiement et toute publication d'image vers un registre.
- AWS, IAM/OIDC, ECR, ECS, EC2, RDS, ALB, stockage externe et Infrastructure as
  Code.
- Choix de l'hébergement, certificats TLS, sauvegardes, supervision et
  restauration.
- Aucun fichier ou guide AWS n'a été créé et aucune commande AWS/Terraform n'a
  été exécutée.
