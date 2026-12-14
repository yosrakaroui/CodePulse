# CodePulse AI

CodePulse AI est une plateforme web qui aide à examiner la sécurité et la maintenabilité d’un dépôt logiciel. Elle réunit l’import de code, l’analyse statique, la consultation des résultats, les rapports, un assistant IA et la lecture de l’historique GitHub Actions.

Le dépôt met aussi en pratique une chaîne CI/CD : GitHub Actions vérifie le code à chaque push et pull request; un workflow distinct peut déployer un commit validé sur une instance AWS EC2 de démonstration.

> Les résultats d’analyse sont des signaux à examiner. Ils ne constituent pas une preuve automatique de vulnérabilité et l’absence d’alerte ne garantit pas l’absence de problème.

## Table des matières

- [Fonctionnalités](#fonctionnalités)
- [Architecture](#architecture)
- [Technologies](#technologies)
- [Démarrer en local](#démarrer-en-local)
- [Analyse et limites des résultats](#analyse-et-limites-des-résultats)
- [CI avec GitHub Actions](#ci-avec-github-actions)
- [CD vers AWS EC2](#cd-vers-aws-ec2)
- [Infrastructure AWS et adresse IP élastique](#infrastructure-aws-et-adresse-ip-élastique)
- [Configuration et secrets](#configuration-et-secrets)
- [Captures et preuves de démonstration](#captures-et-preuves-de-démonstration)
- [Limites connues](#limites-connues)

## Fonctionnalités

- Import d’un dépôt public depuis une URL Git ou GitHub, ou d’une archive ZIP.
- Exploration en lecture seule des fichiers importés.
- Analyses statiques de secrets potentiels, de motifs risqués en Python et JavaScript/TypeScript, ainsi que de complexité et maintenabilité avec Radon.
- Consultation des résultats par catégorie, recherche, filtres, sévérité et favoris.
- Historique des analyses et génération de rapports JSON, HTML et PDF.
- Exécution asynchrone des tâches d’analyse avec Celery et Redis.
- Assistant IA configuré côté serveur, qui reçoit le contexte borné du projet et affiche les réponses comme texte non fiable.
- Consultation en lecture seule des exécutions GitHub Actions et des déploiements.
- Workflow CI qui teste le backend et le frontend, audite les dépendances, vérifie les images Docker et exécute les tests d’intégration de sandbox.
- Workflow CD qui déploie sur l’instance AWS de démonstration après réussite de la CI du commit concerné.

Les résultats affichés par les captures sont des instantanés de démonstration; les nombres changent selon le dépôt et l’exécution. L’analyse de l’application ne lance pas le code du dépôt importé. Les tests du dépôt importé sont une fonction séparée, qui dépend de la sandbox et de la compatibilité du projet.

## Architecture

```mermaid
flowchart LR
    Dev[Développeuse] -->|push ou pull request| GitHub[GitHub]
    GitHub --> CI[GitHub Actions : CI]
    CI -->|CI réussie pour le commit| CD[GitHub Actions : CD]
    CD -->|SSH avec clé dédiée| EC2[EC2 Ubuntu 24.04<br/>18.233.49.99]
    Browser[Navigateur] -->|HTTP :80| Nginx[Nginx reverse proxy]
    Nginx --> Frontend[Frontend React / TypeScript]
    Nginx --> API[Django REST Framework<br/>Gunicorn]
    API --> DB[(PostgreSQL)]
    API --> Redis[(Redis)]
    Worker[Celery worker] --> Redis
    Worker --> DB
    API -. appels IA configurés .-> Provider[Fournisseur compatible OpenAI]
```

En développement, Docker Compose démarre les services backend, frontend, PostgreSQL, Redis et worker. En production, le fichier Compose additionnel ajoute Nginx comme point d’entrée public et retire les ports publics des autres services. Les images Docker sont construites sur l’EC2 lors du déploiement; GitHub Actions ne les publie pas dans un registre.

### Technologies

| Élément | Technologie | Rôle dans le projet |
|---|---|---|
| Interface web | React, TypeScript, Vite/TanStack Start | Tableau de bord et modules utilisateur |
| API | Django 6, Django REST Framework, Gunicorn | Authentification, projets, analyses, résultats et rapports |
| Données | PostgreSQL | Persistance des comptes, projets, analyses et findings |
| Tâches asynchrones | Celery et Redis | Exécution des imports et analyses en arrière-plan |
| Conteneurs | Docker et Docker Compose | Environnements reproductibles en développement et en production |
| Analyse | Radon, detect-secrets, contrôles AST et heuristiques | Signaux de maintenabilité, secrets potentiels et motifs risqués |
| Vérification de code | Ruff, pytest, Vitest, ESLint | Style et tests backend/frontend |
| CI/CD | GitHub Actions | Validation continue et déploiement contrôlé |
| Infrastructure de démonstration | AWS EC2, Terraform, Elastic IP | Hébergement public temporaire de la démonstration |

## Démarrer en local

Prérequis : Docker Desktop avec Docker Compose, Git et une copie du dépôt.

Dans PowerShell, à la racine du dépôt :

```powershell
Copy-Item .env.example .env
```

Éditez `.env` localement et remplacez les valeurs `CHANGE_ME` requises. Ne partagez pas ce fichier et ne le commitez pas. Puis démarrez l’application :

```powershell
docker compose up -d --build
docker compose ps
```

- Interface : [http://localhost:5174](http://localhost:5174)
- API : [http://localhost:8001/api](http://localhost:8001/api)
- Contrôle de disponibilité : [http://localhost:8001/api/health/ready/](http://localhost:8001/api/health/ready/)

Pour consulter les journaux ou arrêter les conteneurs :

```powershell
docker compose logs -f --tail=200
docker compose down
```

`docker compose down` conserve les volumes de données. N’ajoutez pas `-v` sauf si vous voulez explicitement supprimer les données locales.

Le Compose de développement active la sandbox et monte le socket Docker dans le worker pour les exécutions locales. Ce montage donne des privilèges importants à ce service; le profil de production le retire et désactive la sandbox.

## Analyse et limites des résultats

La démonstration AWS a importé le dépôt public `yosrakaroui/CodePulse` sur sa branche `feature-y`. Les captures montrent une analyse de **435 fichiers** et **192 résultats**; ces valeurs décrivent cette exécution uniquement.

Les contrôles effectivement visibles dans cette exécution sont Radon, les heuristiques JavaScript/TypeScript, les heuristiques AST Python et detect-secrets. Semgrep et ESLint sont facultatifs et nécessitent la sandbox Docker. Dans la configuration AWS actuelle, `SANDBOX_ENABLED=false` : ne pas présenter l’exécution de tests ni ces analyseurs en sandbox comme fonctionnels sur l’instance de démonstration.

La détection de secrets masque les valeurs détectées dans les résultats. Certaines règles reposent sur des motifs; des faux positifs sont possibles. Une revue humaine reste nécessaire avant de traiter un finding comme vulnérabilité confirmée.

L’assistant IA a répondu pendant la démonstration avec le modèle `openai/gpt-oss-120b` via l’API compatible Groq. Sa réponse de test contenait des nombres incohérents avec le total affiché par l’application. Vérifiez les findings dans les pages Security, Code Smells ou Reports; ne reprenez pas une affirmation de l’assistant sans la recouper.

## CI avec GitHub Actions

Le workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) se déclenche sur chaque `push` et chaque `pull_request`. Il possède la permission `contents: read`. Les jobs sont indépendants et peuvent s’exécuter en parallèle; aucun `needs` ne les séquence. Une pull request n’est donc pas fusionnée automatiquement par ce workflow : les règles de protection de branche déterminent séparément si ces checks sont obligatoires.

| Job | Étapes réellement exécutées | Condition d’échec |
|---|---|---|
| **Backend checks** | PostgreSQL 16 et Redis 7.4 comme services; Python 3.12; installation de `backend/requirements-dev.txt`; `ruff check .`; `pytest`. | Ruff ou les tests échouent, ou les dépendances/services ne démarrent pas. |
| **Frontend checks** | Node.js 24; `npm ci`; `npm test`; `npm run lint`; `npm run build`. | Une installation, un test, le lint ou le build échoue. |
| **Security checks** | Récupération complète de l’historique Git; installation de `pip-audit`; audit de `backend/requirements-dev.txt`; Gitleaks Action v3. Les commentaires automatiques Gitleaks sont désactivés. | Une dépendance vulnérable signalée ou une détection de secret fait échouer le job. |
| **Sandbox integration checks** | PostgreSQL, Redis et Docker Buildx; validation Compose; construction locale des images sandbox Python et Node; tests d’intégration marqués `sandbox`. | La configuration, la construction d’image ou un test d’intégration échoue. |
| **Container image checks** | Matrice de construction locale des images backend, worker, frontend, sandbox Python et sandbox Node, puis scan Trivy des vulnérabilités HIGH et CRITICAL non corrigées. | Le build échoue ou Trivy trouve une vulnérabilité HIGH/CRITICAL. |

Les images de la CI sont chargées localement sur le runner pour être testées/scannées; cette étape ne les pousse pas vers Docker Hub, GHCR ou ECR. Les identifiants de test de PostgreSQL et la clé Django de CI sont des valeurs jetables définies dans le workflow, pas des secrets de production. Gitleaks reçoit le `GITHUB_TOKEN` fourni par Actions; aucune clé de fournisseur ni clé AWS n’est requise par la CI.

```mermaid
flowchart TD
    Trigger[Push ou pull request] --> Backend[Backend checks]
    Trigger --> Frontend[Frontend checks]
    Trigger --> Security[Security checks]
    Trigger --> Sandbox[Sandbox integration checks]
    Trigger --> Images[Build et scan des images]
    Backend --> Green{Tous les checks requis réussissent ?}
    Frontend --> Green
    Security --> Green
    Sandbox --> Green
    Images --> Green
    Green -->|oui, commit sur deploy/aws-demo| Deploy[Workflow CD]
    Green -->|non| Stop[Pas de déploiement]
```

## CD vers AWS EC2

Le workflow [`.github/workflows/deploy.yml`](https://github.com/yosrakaroui/CodePulse/blob/feature-y/.github/workflows/deploy.yml) accepte un push sur `deploy/aws-demo` et `workflow_dispatch`. Le lancement manuel doit sélectionner `deploy/aws-demo`; le script distant refuse les autres branches. Pour que GitHub affiche le bouton **Run workflow** dans l’onglet Actions, le fichier de workflow existe aussi sur la branche par défaut `feature-y`.

Le job :

1. Interroge l’API GitHub et attend la réussite du workflow CI `ci.yml` pour le **même SHA**, sur la branche `deploy/aws-demo` et pour l’événement `push`.
2. Charge les secrets de l’environnement GitHub `production`, écrit la clé privée dans un fichier temporaire protégé et configure `known_hosts` avec la clé d’hôte épinglée.
3. Refuse les commits qui ne sont pas un SHA complet ou dont la référence n’est pas `deploy/aws-demo`.
4. Se connecte en SSH et lance uniquement `sudo -n /usr/local/sbin/codepulse-deploy <SHA>`.
5. Efface les fichiers SSH temporaires même si le job échoue.

Le workflow configure l’environnement `production` avec l’URL `http://18.233.49.99`. Les secrets attendus dans cet environnement sont `EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY` et `EC2_KNOWN_HOSTS`. Leur contenu n’est pas dans le dépôt.

Le script root-owned [`infra/aws-demo/deploy-release.sh`](https://github.com/yosrakaroui/CodePulse/blob/deploy/aws-demo/infra/aws-demo/deploy-release.sh), installé sur le serveur sous `/usr/local/sbin/codepulse-deploy`, récupère le commit demandé dans un répertoire de release dédié. Il utilise `docker compose -f docker-compose.yml -f docker-compose.prod.yml config -q`, démarre les services avec `up -d --build`, applique les migrations, puis interroge `/api/health/ready/` pendant au plus trois minutes. Le déploiement échoue si la réponse n’est pas HTTP 200 avec `status: ok`. Les volumes Docker ne sont pas supprimés. Les migrations de base ne sont pas automatiquement annulées en cas de retour arrière du code.

Le premier déploiement automatisé consigné a réussi (CD run `49377764498`, commit `a77898d`). Un déploiement ultérieur a aussi été enregistré comme réussi (deployment `8547078673`). Les captures ci-dessous sont des instantanés de l’application et de l’infrastructure à différentes étapes; consultez l’onglet Actions pour l’état le plus récent.

**Port SSH :** le workflow ne modifie pas les règles du groupe de sécurité. Un runner GitHub hébergé doit pouvoir atteindre le port 22 pendant le run; dans le Learner Lab, l’accès a été ouvert temporairement pour le déploiement, puis refermé. La configuration documentée dans Terraform limite SSH à une adresse IPv4 `/32`. Ne laissez pas le port ouvert à tout Internet.

## Infrastructure AWS et adresse IP élastique

La démonstration s’exécute dans AWS Academy Learner Lab, région `us-east-1` :

- EC2 **Ubuntu 24.04**, type `t3.medium`.
- Volume système EBS **gp3 chiffré de 30 Gio**.
- Groupe de sécurité : HTTP TCP/80 accessible publiquement; SSH TCP/22 limité à une adresse IPv4 `/32` en configuration normale.
- Adresse IP élastique utilisée pour l’accès public : [`18.233.49.99`](http://18.233.49.99).
- Terraform décrit l’instance, le groupe de sécurité, l’adresse élastique et le script d’amorçage dans [`infra/aws-demo/`](https://github.com/yosrakaroui/CodePulse/tree/deploy/aws-demo/infra/aws-demo/). Les fichiers d’état et variables Terraform restent locaux et ne sont pas publiés.

Une **Elastic IP** est une adresse IPv4 publique réservée dans AWS et associée à l’instance. Elle fournit un point d’accès stable quand l’adresse publique éphémère d’une instance pourrait changer après un arrêt/redémarrage. Dans Learner Lab, les ressources et leur coût restent soumis aux limites et règles du laboratoire; arrêter l’EC2 ne garantit pas que l’IP et le stockage EBS cessent d’être facturés.

En production, Nginx reçoit le trafic HTTP sur le port 80 et le route vers le frontend ou l’API. Les ports du backend (8000), du frontend (8080), de PostgreSQL (5432) et de Redis (6379) ne sont pas publiés comme ports hôtes dans la configuration Compose de production. Le worker Celery communique sur le réseau Docker. La sandbox reste désactivée sur l’EC2.

La connexion SSH de déploiement utilise le compte Linux non-root `codepulse-deploy`, une clé privée dédiée, une clé d’hôte vérifiée et un script privilégié limité. Le compte ne reçoit pas l’appartenance directe au groupe `docker`.

**Accès de démonstration :** [http://18.233.49.99](http://18.233.49.99). Le site est en HTTP sans domaine ni HTTPS. N’y saisissez pas de mot de passe réutilisé ni de données sensibles. L’instance peut être arrêtée entre les présentations.

## Configuration et secrets

Le modèle de configuration local est [`.env.example`](.env.example). Copiez-le vers `.env`, puis configurez les valeurs nécessaires à votre environnement. Le fichier `.env` réel, les clés SSH, les identifiants AWS temporaires, les états Terraform (`*.tfstate`), les variables Terraform (`*.tfvars`) et les plans ne doivent jamais être commités.

Les noms de variables sensibles ou liées aux intégrations sont documentés dans le modèle :

- `DJANGO_SECRET_KEY`, `POSTGRES_PASSWORD` : application et base de données.
- `GITHUB_OAUTH_CLIENT_ID`, `GITHUB_OAUTH_CLIENT_SECRET`, `GITHUB_TOKEN_ENCRYPTION_KEY` : OAuth GitHub et chiffrement des jetons stockés.
- `ASSISTANT_API_KEY` : fournisseur IA, si l’assistant est activé.
- `GITHUB_TOKEN` : facultatif pour les limites API et l’accès en lecture autorisé.
- `EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY`, `EC2_KNOWN_HOSTS` : secrets GitHub de l’environnement `production`, utilisés par le CD.

Ne mettez jamais la valeur de ces secrets dans le README, dans une capture, dans une commande copiée dans un terminal partagé ou dans les journaux. Pour le CD, configurez-les dans **GitHub → Settings → Environments → production → Environment secrets**.

## Captures et preuves de démonstration

Les copies des captures qui révélaient des informations de compte ont été expurgées avant leur ajout. Les captures montrent différents instants de la démonstration et ne remplacent pas une vérification en direct.

### B. Preuves du déploiement AWS

#### Instance EC2 en cours d’exécution

La console montre l’instance `codepulse-demo` en état `Running`, de type `t3.medium`, ainsi que son adresse IPv4 publique. L’identifiant de compte et l’adresse e-mail de l’en-tête sont masqués dans la copie du README.

![Détails de l’instance EC2 de démonstration](docs/screenshots/aws-ec2-instance-details.png)

La liste d’instances montre également les contrôles d’état AWS réussis au moment de la capture.

![Liste EC2 avec l’instance de démonstration en cours](docs/screenshots/aws-ec2-instances-running.png)

#### Adresse IP élastique

La console confirme l’adresse `18.233.49.99` et son association à l’instance de démonstration.

![Adresse IP élastique associée à CodePulse](docs/screenshots/aws-elastic-ip.png)

#### Groupe de sécurité

La capture montre les entrées HTTP (80) et SSH (22). Le détail de la règle SSH est géré par Terraform et doit rester limité à une adresse `/32`, sauf ouverture temporaire nécessaire à un run de déploiement.

![Règles entrantes du groupe de sécurité AWS](docs/screenshots/aws-security-group.png)

Ces captures établissent l’état de l’instance, l’adresse IPv4 élastique associée et les règles réseau visibles au moment de la démonstration. Elles ne prouvent pas à elles seules l’état actuel du service ni le résultat d’un run CD.

### C. Fonctionnement de l’application déployée sur AWS

#### Connexion et autorisation GitHub

La page de connexion répond sur l’adresse publique de l’instance. Google est désactivé, tandis que le bouton GitHub est disponible. Les captures sont en HTTP, pour cette démonstration uniquement.

![Page de connexion de CodePulse sur AWS](docs/screenshots/production-login.png)

L’écran de consentement montre l’autorisation de CodePulse-Deployement et l’URL de retour vers l’instance AWS.

![Consentement OAuth GitHub vers l’application déployée](docs/screenshots/github-oauth-consent.png)

#### Import et tableau de bord

L’import d’un dépôt public par URL a été testé; les dépôts privés ne sont pas autorisés pendant cette démonstration HTTP. Le tableau de bord ci-dessous affiche le projet importé et les indicateurs de l’analyse terminée. Les nombres sont ceux de la capture et ne sont pas des valeurs en temps réel.

![Fenêtre d’import GitHub](docs/screenshots/production-import-github.png)

![Tableau de bord CodePulse sur AWS](docs/screenshots/production-dashboard.png)

#### Lancement et résultat d’analyse

La première capture montre les analyseurs disponibles sur l’instance. La seconde montre 435 fichiers analysés et 192 résultats; l’interface signale une troncature par les limites backend. Ces alertes heuristiques doivent être vérifiées et ne sont pas des vulnérabilités confirmées.

![Sélection des analyseurs disponibles sur AWS](docs/screenshots/production-analysis-options.png)

![Résultat de l’analyse terminée sur AWS](docs/screenshots/production-analysis-complete.png)

#### Assistant IA

La capture montre une réponse reçue de l’assistant configuré. Le texte généré reste à confronter aux données du projet avant d’être considéré comme exact.

![Réponse de l’assistant IA sur AWS](docs/screenshots/production-assistant.png)

#### Historique CI et rapports

CodePulse consulte les exécutions GitHub Actions en lecture seule; les statuts visibles correspondent à l’instant de la capture. La page Rapports présente l’historique et les exports JSON, HTML et PDF.

![Historique des workflows CI dans CodePulse](docs/screenshots/production-ci-history.png)

La page Déploiements de CodePulse affiche les environnements GitHub observés en lecture seule. La capture montre deux entrées `production` pour `deploy/aws-demo` : un déploiement marqué `Success` et une entrée précédente `Inactive`, avec leurs références de commit. Ces statuts correspondent à l’instant de la capture et doivent être revérifiés dans GitHub pour connaître l’état actuel.

![Historique des déploiements AWS affiché dans CodePulse](docs/screenshots/production-deployments-history.png)

![Historique des analyses et exports de rapports](docs/screenshots/production-reports.png)

## Limites connues

- L’URL de démonstration utilise HTTP, sans nom de domaine ni HTTPS. OAuth sur HTTP est réservé à cette démonstration temporaire.
- Google OAuth n’est pas configuré; le bouton reste désactivé.
- L’import testé est un dépôt public. Ne pas autoriser d’accès à des dépôts privés pendant la démonstration HTTP.
- La sandbox et l’exécution de tests du projet importé sont désactivées sur l’EC2; le job d’intégration sandbox de la CI est un environnement séparé.
- L’assistant dépend d’un fournisseur et de ses quotas; ses réponses peuvent contenir des erreurs factuelles.
- Les findings sont heuristiques et l’analyse peut être tronquée par les limites backend.
- L’application de démonstration utilise PostgreSQL et Redis hébergés sur la même EC2; elle ne fournit pas une architecture haute disponibilité ni une base managée.
- L’arrêt de l’instance ne supprime pas l’adresse IP élastique ni le volume EBS. Surveillez le budget Learner Lab et nettoyez les ressources uniquement lorsque vous êtes certaine de ne plus en avoir besoin.

---

*Documentation rédigée à partir des workflows, fichiers Compose, Dockerfiles, configuration Terraform, journal/runbook de déploiement et captures fournies. Les captures AWS et application intégrées ont été expurgées pour masquer les informations de compte.*
