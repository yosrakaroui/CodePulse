# CodePulse AI

**CodePulse aide les équipes à repérer et examiner les risques de sécurité et de maintenabilité dans un projet logiciel.**

La plateforme rassemble dans un même espace l’import du code, l’analyse statique, l’examen des résultats, l’exécution isolée de tests, l’assistance IA et la consultation de l’historique CI GitHub Actions. L’objectif est de rendre les signaux techniques plus faciles à comprendre et à prioriser.

> Les captures ci-dessous montrent une démonstration réelle de l’application. Les nombres affichés sont ceux de cette démonstration et peuvent varier selon le projet analysé.

## Ce que CodePulse apporte

- **Une vue d’ensemble** : retrouver le projet, les résultats récents et les modules disponibles au même endroit.
- **Une analyse guidée** : importer un projet, choisir les analyseurs et suivre leur exécution.
- **Des résultats exploitables** : consulter le niveau de sévérité, le fichier concerné, l’extrait masqué si nécessaire et une recommandation de vérification.
- **Un environnement plus sûr pour les outils** : les analyseurs et tests concernés s’exécutent dans des conteneurs Docker isolés, sans réseau et avec des restrictions de sécurité.
- **Un partage facilité** : exporter les rapports et consulter l’historique des analyses.

Les résultats sont des **indicateurs à vérifier par une personne**. Ils ne confirment pas automatiquement une vulnérabilité et une analyse sans résultat ne garantit pas l’absence de problème.

## Parcours de démonstration

### 1. Démarrer avec un espace vide

Le tableau de bord présente les deux façons de commencer : importer une archive ZIP ou un dépôt Git.

<img src="docs/screenshots/demo-01-dashboard-empty.png" alt="Tableau de bord sans projet avec les options d'import" width="1000">

### 2. Importer le code

Une archive ZIP peut être importée depuis l’interface, avec une limite affichée de 10 Mo. Le code importé est conservé côté backend pour l’analyse.

<img src="docs/screenshots/demo-02-import-zip.png" alt="Fenêtre d'import d'une archive ZIP" width="1000">

L’onglet GitHub permet de retrouver ses dépôts après connexion ou d’importer un dépôt public par URL.

<img src="docs/screenshots/demo-03-import-github.png" alt="Options d'import depuis GitHub ou par URL" width="1000">

Le formulaire Git permet de préciser une URL de dépôt. La capture indique une limite de 2 000 fichiers et 20 Mo de sources analysables.

<img src="docs/screenshots/demo-04-import-git-url.png" alt="Formulaire d'import d'un dépôt Git" width="1000">

### 3. Comprendre l’état du projet

Après import et analyse, le tableau de bord rassemble les indicateurs principaux. Dans cette capture : **419 fichiers**, **177 résultats**, dont **100 classés Critique ou Élevé**, et une couverture d’analyse de **1 projet sur 4**.

<img src="docs/screenshots/demo-05-dashboard-project.png" alt="Tableau de bord d'un projet analysé" width="1000">

Ces chiffres décrivent uniquement l’état de ce projet et de cette exécution. La tuile de couverture des tests est vide, et la tuile CI/CD du tableau de bord affiche « Disabled » dans cette capture.

### 4. Choisir les contrôles à lancer

L’utilisateur peut sélectionner les analyseurs disponibles pour le projet. L’interface explique le rôle de chaque contrôle avant le lancement.

<img src="docs/screenshots/demo-06-analysis-select.png" alt="Sélection des analyseurs disponibles" width="1000">

La liste comprend notamment la détection de secrets, les heuristiques Python et JavaScript/TypeScript, Radon, Semgrep et ESLint. Les outils Semgrep et ESLint s’exécutent dans la sandbox Docker selon la configuration indiquée par l’application.

<img src="docs/screenshots/demo-07-analysis-analyzers.png" alt="Détail des analyseurs de complexité et de qualité" width="1000">

### 5. Suivre l’exécution et lire son résultat

Pendant le traitement, l’interface affiche l’état d’avancement de l’analyse.

<img src="docs/screenshots/demo-08-analysis-running.png" alt="Analyse en cours" width="1000">

Une fois terminée, le récapitulatif indique les fichiers analysés, le nombre de résultats et le statut de chaque analyseur. Cette exécution porte sur 419 fichiers et affiche 177 résultats. L’interface signale aussi que les résultats ont été tronqués par les limites du backend.

<img src="docs/screenshots/demo-09-analysis-completed.png" alt="Analyse terminée et statut des analyseurs" width="1000">

### 6. Examiner les résultats de sécurité et de maintenabilité

La page **Security** affiche **93 résultats** et permet de rechercher et filtrer les alertes. Dans cette capture, une valeur ressemblant à un secret est signalée ; son contenu est masqué et n’est pas conservé dans le résultat affiché.

<img src="docs/screenshots/demo-10-security-findings.png" alt="Résultats de sécurité avec valeurs sensibles masquées" width="1000">

La page **Code Smells** affiche **84 résultats** et met en évidence des indicateurs de maintenabilité. Ici, l’analyse Radon signale notamment un indice de maintenabilité faible. Ce type de signal aide à repérer les fichiers à examiner en priorité.

<img src="docs/screenshots/demo-11-code-smells.png" alt="Résultats d'analyse de maintenabilité" width="1000">

### 7. Lancer des tests dans la sandbox

La page Testing présente les frameworks pris en charge et les restrictions de la sandbox : réseau désactivé, système de fichiers racine en lecture seule, utilisateur non privilégié et limites de ressources.

<img src="docs/screenshots/demo-12-testing-sandbox.png" alt="Configuration de la sandbox et historique des tests" width="1000">

**Limite visible dans cette capture :** la dernière exécution Jest est indiquée comme échouée avec `0/0` tests. La sandbox est activée, mais cette capture ne démontre pas la réussite de cette exécution ; la configuration et les dépendances de tests propres à chaque projet doivent être vérifiées.

### 8. Consulter la CI GitHub Actions

La page CI/CD affiche en lecture seule les exécutions GitHub Actions du dépôt. La capture montre une exécution réussie et ses jobs, notamment les contrôles backend, frontend, sécurité et les vérifications d’images Docker.

<img src="docs/screenshots/demo-13-github-actions.png" alt="Historique GitHub Actions et jobs réussis" width="1000">

CodePulse consulte l’historique : cette page ne lance ni ne modifie les workflows GitHub Actions. La capture montre l’état du workflow à ce moment-là ; elle ne constitue pas une garantie pour les exécutions futures.

### 9. Demander une explication à l’assistant IA

L’assistant répond à une question sur les résultats du projet. Dans l’exemple, il distingue les résultats critiques des résultats élevés à partir du contexte disponible. Les réponses sont affichées en texte et ne sont pas exécutées comme du code.

<img src="docs/screenshots/demo-14-ai-assistant.png" alt="Assistant IA répondant à une question sur les résultats" width="1000">

L’assistant nécessite un fournisseur compatible configuré côté serveur. Sa disponibilité dépend de cette configuration et des limites du fournisseur.

### 10. Partager les rapports

La page Reports rassemble les analyses terminées, leur historique et les exports disponibles en **JSON**, **HTML** et **PDF**.

<img src="docs/screenshots/demo-15-reports.png" alt="Historique et téléchargements de rapports JSON HTML et PDF" width="1000">

## Fonctionnalités montrées dans cette démonstration

- Import d’un projet par ZIP ou dépôt Git/GitHub.
- Analyse statique avec plusieurs contrôles de sécurité et de qualité du code.
- Affichage et filtrage des résultats, avec contexte de fichier et recommandations.
- Exécution de tests dans une sandbox Docker isolée, sous réserve de compatibilité du projet testé.
- Assistant IA configuré côté serveur et limité au contexte disponible.
- Historique des analyses et exports JSON, HTML et PDF.
- Consultation en lecture seule de l’historique GitHub Actions.

## Limites à garder en tête

- Les résultats de sécurité et de qualité sont des signaux heuristiques qui demandent une revue humaine.
- Les limites de taille et de volume peuvent tronquer une analyse.
- La réussite d’une exécution de test dépend aussi du framework, des dépendances et de la configuration du dépôt analysé.
- L’assistant dépend du fournisseur et de ses quotas ; il n’est pas nécessaire au fonctionnement des analyses statiques.
- L’historique GitHub Actions est consulté en lecture seule. Les captures ne démontrent pas qu’un déploiement de production a été déclenché ou validé.

## Accès au compte

La création de compte et la connexion par e-mail sont présentées ici. Les captures d’authentification masquent les champs personnels ; les options de connexion sociale affichées comme « Soon » dans ces captures ne sont pas présentées comme validées.

### Créer un compte

<img src="docs/screenshots/account-01-sign-up.png" alt="Création de compte CodePulse" width="800">

### Se connecter

<img src="docs/screenshots/account-02-log-in.png" alt="Connexion à CodePulse avec les données personnelles masquées" width="800">

## Technologies principales

Django REST Framework · React · TypeScript · PostgreSQL · Redis · Celery · Docker · GitHub Actions

---

*Les captures de démonstration ont été prises le 13 décembre 2026. Les informations de compte visibles ont été masquées dans les copies intégrées à ce README.*
