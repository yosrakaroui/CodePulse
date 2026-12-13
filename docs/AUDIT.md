# Audit initial de CodePulse

Date : 13 décembre 2026

Cet audit décrit l'état observé avant la phase d'activation. Il ne contient
aucune valeur du fichier `.env` ni aucun secret.

## État du dépôt

- Branche examinée : `feature-y`.
- Le dépôt était propre au début de l'audit.
- Docker Compose avait déjà lancé les cinq services : PostgreSQL, Redis,
  backend, worker Celery et frontend. Les cinq étaient signalés sains.
- Le worker dispose du socket Docker local et peut contacter le moteur Docker
  (version 28.5.1). Les images d'exécution pytest/Vitest de la sandbox ne sont
  toutefois pas encore construites.

## Fonctionnalités constatées

- Import de projets, analyses statiques, consultation des résultats et rapports
  sont présents dans le produit.
- Le lancement de tâches asynchrones Celery fonctionne : le worker est sain.
- L'exécution de tests projet utilise une sandbox Docker dédiée. Le backend
  appelle le client Docker du worker et les tests d'intégration sandbox sont
  explicitement opt-in.
- Les modules Assistant, CI/CD et Deployments sont pilotés par configuration.
  CI/CD et Deployments utilisent actuellement l'intégration GitLab en lecture
  seule dans le code produit. Le workflow de vérification du dépôt est GitHub
  Actions. Le besoin de cette mission est donc un changement d'intégration dans
  l'interface produit, sans ajouter GitLab CI.
- L'assistant accepte un fournisseur compatible OpenAI et expose des réglages
  serveur dédiés ; aucune clé n'est nécessaire pour l'assistant désactivé.
- Le profil Compose de production désactive explicitement la sandbox, ce qui
  évite de donner accès au socket Docker au processus de production.

## Vérifications exécutées

| Vérification | Résultat |
| --- | --- |
| Services Docker Compose | 5 services actifs et sains |
| Accès au moteur Docker depuis le worker | OK, moteur 28.5.1 |
| Tests frontend (`npm test -- --run`) | Réussite, 35 tests dans 5 fichiers |
| Lint frontend (`npm run lint`) | Échec : environ 16 000 erreurs Prettier liées aux CRLF sur Windows |
| Build frontend (`npm run build`) | Réussite, avertissements sur un chunk client volumineux et un plugin de chemins |
| Pytest dans le conteneur backend courant | Non exécutable : `pytest` absent de l'image locale |
| Ruff dans le conteneur backend courant | Non exécutable : `ruff` absent de l'image locale |
| GitHub CLI | Non installé dans cet environnement |

Les tests backend devront être lancés dans un environnement de développement
complet ou via la CI, où les dépendances de développement sont installées.

## Risques et travaux à traiter

1. Définir une politique cohérente de fins de ligne pour que le lint soit
   identique sous Windows et Linux, puis corriger tout vrai problème de lint.
2. Construire et vérifier les images de sandbox avec les chemins Dockerfile
   existants avant d'activer l'exécution de tests.
3. Ajouter Redis à la CI backend si les tests asynchrones en ont besoin et
   exécuter les tests backend dans l'environnement prévu par le workflow.
4. Relier les pages CI/CD de l'application à GitHub Actions et documenter les
   états non disponibles sans jeton, sans créer de workflow de déploiement.
5. Examiner les pages Assistant et Deployments et leurs tests avant activation.
6. Construire les images applicatives dans la CI sans les publier, puis y
   ajouter une analyse de vulnérabilités des images.
7. Ne pas exécuter `docker compose down -v` sans export ou sauvegarde validée :
   cette commande supprimerait les volumes persistants de PostgreSQL et Redis.

## Limites de cet audit

L'application reste lancée localement pour éviter d'interrompre les données et
la session de démonstration. Les contrôles backend n'ont pas pu être lancés
depuis l'image locale courante. Le rendu visuel interactif de chaque page doit
encore être validé pendant la phase de vérification.
