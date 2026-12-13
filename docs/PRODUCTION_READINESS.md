# Préparation à la production (hors CD)

Ce document décrit les contrôles de préparation présents dans le dépôt. Il ne
décrit ni déploiement automatique ni configuration AWS.

## Configuration serveur

1. Copier `.env.example` vers `.env` et remplacer chaque valeur `CHANGE_ME`.
2. Générer une clé Django aléatoire d'au moins 50 caractères. Définir une liste
   explicite d'hôtes dans `DJANGO_ALLOWED_HOSTS` et les origines HTTPS dans
   `DJANGO_CSRF_TRUSTED_ORIGINS`.
3. Garder `DJANGO_DEBUG=false`, `ENABLE_API_DOCS=false` et
   `SANDBOX_ENABLED=false` dans un environnement public.
4. Définir `VITE_API_URL` comme URL publique HTTPS de l'API avant de construire
   le frontend.
5. Ne pas commiter `.env`. Les clés assistant, GitHub, GitLab et SonarQube restent
   côté serveur.

## Images et services

- Les Dockerfiles backend et frontend utilisent des étapes de construction
  séparées et un utilisateur non administrateur à l'exécution.
- Le backend sert les fichiers statiques Django via WhiteNoise après
  `collectstatic`.
- PostgreSQL, Redis, backend, worker et frontend ont des contrôles de santé dans
  Compose.
- Le profil `docker-compose.prod.yml` désactive la sandbox et enlève le montage
  du socket Docker du worker. Le montage du socket existe uniquement dans
  Compose local pour l'exécution sandbox.
- La CI construit les images et les scanne avec Trivy, sans les publier.

Pour vérifier la configuration Compose sur un poste local où `.env` est rempli
et relire l'état des conteneurs :

```powershell
docker compose -f docker-compose.yml -f docker-compose.prod.yml config -q
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
```

Le profil Compose de production fourni est destiné à une vérification locale
« production-like ». Il conserve des ports localhost et désactive la redirection
HTTPS. Un reverse proxy TLS, les certificats, le stockage persistant, la
surveillance et la gestion des sauvegardes restent à choisir pour une vraie
plateforme d'hébergement.

## Sandbox de test

Construire les images locales depuis PowerShell :

```powershell
./scripts/build-sandbox-images.ps1
```

Ou depuis un shell Bash :

```bash
./scripts/build-sandbox-images.sh
```

Ces images fournissent pytest/pytest-cov et Jest/Vitest/ESLint. Les tests de
projet tournent sans réseau, avec racine en lecture seule, utilisateur dédié,
capacités Linux retirées, limites CPU/mémoire/processus et suppression du
conteneur après le test. Le code importé n'est jamais exécuté pendant l'analyse
statique. Le worker de développement a accès au socket Docker de la machine,
mais les conteneurs de projet ne le reçoivent jamais. Cette configuration locale
ne doit pas être copiée telle quelle sur un serveur partagé.

## Intégrations de produit

- `GITHUB_ACTIONS_ENABLED=true` active la consultation en lecture seule des
  workflows et déploiements GitHub pour les projets importés depuis GitHub.
- Les dépôts publics peuvent fonctionner sans `GITHUB_TOKEN`. Un dépôt privé
  demande un jeton fine-grained côté serveur avec Actions: read-only et
  Deployments: read.
- L'assistant reste inactif tant que `ASSISTANT_ENABLED`, `ASSISTANT_BASE_URL` et
  `ASSISTANT_MODEL` ne sont pas définis. La clé est facultative pour un serveur
  local compatible qui n'en exige pas, mais nécessaire pour la plupart des
  fournisseurs hébergés.
- L'intégration GitLab existante reste disponible séparément pour sa lecture
  seule, avec sa propre configuration.

## Hors périmètre restant

La CD, la publication d'images, un environnement public, les certificats TLS,
les sauvegardes et la restauration restent à concevoir. Aucun workflow de
déploiement ni réglage AWS n'est inclus dans cette préparation.
