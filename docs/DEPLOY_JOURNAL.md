# Journal de déploiement AWS — CodePulse

> Ne jamais inscrire de clé, jeton, mot de passe, contenu de `.env`, clé privée ou sortie contenant des identifiants temporaires dans ce journal.

## État actuel

- Date de préparation : 14 décembre 2026.
- Cible : AWS Learner Lab, région `us-east-1`, démonstrations seulement.
- Budget connu : 50 USD pour le lab ; la capture partagée indiquait 1,80 USD consommé. Le suivi du lab peut avoir 8 à 12 heures de retard.
- Version actuellement en ligne : commit local `7641b6d` sur `deploy/aws-demo`, déployé le 14 décembre 2026.
- Domaine : aucun domaine utilisable pour cette démonstration.
- Sandbox CodePulse : désactivée au premier déploiement.
- Ressources AWS : phases 1 à 3 créées et vérifiées ; l’application répond sur l’IP élastique.

## Phase 1 — Infrastructure

### Préparation locale

- Installé Terraform avec `winget install --id Hashicorp.Terraform --exact --silent --accept-package-agreements --accept-source-agreements` (Terraform 1.17.3).
- Installé AWS CLI avec `winget install --id Amazon.AWSCLI --exact --silent --accept-package-agreements --accept-source-agreements` (AWS CLI 2.43.7).
- Ajouté des règles `.gitignore` pour `.terraform/`, les fichiers d’état, les variables locales et les plans Terraform.
- Créé `infra/aws-demo/` : configuration pour Ubuntu 24.04, EC2 `t3.medium`, volume chiffré gp3 de 30 GiB, groupe de sécurité (HTTP 80 public, SSH 22 limité à un IPv4 `/32`) et IP élastique.
- L’instance n’attache pas `LabInstanceProfile` : cette application n’a pas besoin d’appeler d’autres services AWS depuis l’EC2, et le moindre privilège évite de donner au serveur des accès AWS superflus.
- Ajouté `configure-lab-credentials.ps1`, qui recueille les identifiants temporaires en saisie masquée et les enregistre dans le profil AWS CLI local `codepulse-lab`. Aucune valeur d’identifiant n’a été reçue ou journalisée par cette session.
- Le CIDR SSH `/32` de cette machine a été écrit dans `terraform.tfvars`, fichier local ignoré par Git.
- Le script de démarrage installe Docker, le plugin Compose et Git. Il ne lit aucun secret.
- `terraform init` a téléchargé le fournisseur AWS `hashicorp/aws` v5.100.0 et a réussi.
- `terraform validate` et `terraform fmt -check` ont réussi.
- Le profil AWS local a été vérifié par STS sans afficher l’identifiant du compte.
- `terraform plan` a prévu 3 créations, 0 modification et 0 suppression. `terraform apply` a réussi : une EC2, un groupe de sécurité et une IP élastique ont été créés.
- Le démarrage cloud-init est terminé. Sur l’instance, Docker 29.1.3 est actif, Docker Compose 2.40.3 et Git 2.43.0 sont installés.

### Restrictions et points à contrôler

- Learner Lab limite fortement IAM ; `iam:GetRole` sur le rôle de session a répondu `AccessDenied`.
- La console EC2 propose `LabInstanceProfile`, mais la configuration ne l’attache pas : aucun accès AWS depuis l’instance n’est requis.
- L’instance est joignable par SSH depuis l’IP autorisée ; `cloud-init` et Docker ont été vérifiés.
- Le profil AWS local contient des identifiants temporaires. Ils expireront et devront être renouvelés depuis AWS Details avant les prochaines commandes AWS.

## Phase 2 — Configuration de production

- Réécrit `docker-compose.prod.yml` pour utiliser Nginx comme entrée publique unique sur le port 80, router `/api/` vers Django et les autres chemins vers le frontend.
- Le backend, le frontend, PostgreSQL et Redis n’ont pas de ports publiés dans la configuration fusionnée.
- La configuration de production enlève au worker le montage Docker et le groupe root, et garde `SANDBOX_ENABLED=false`.
- Le frontend reçoit `VITE_API_URL` au build sous forme d’URL absolue `http://<IP>/api`, conformément à son client HTTP.
- Django production garde `DEBUG=false`, désactive la redirection HTTPS/HSTS pour cette démo HTTP, et permet de rendre configurables les drapeaux Secure des cookies. En HTTP, `.env` devra les fixer à `false`.
- Ajouté les instructions de paramètres de démo HTTP à `.env.example` sans toucher au `.env` réel.
- Vérification : `docker compose ... config -q` réussie. La configuration résolue publie uniquement le port 80 du proxy ; aucun port backend/frontend/db/redis, aucun montage Docker dans le worker.
- Recherche dans le code : pas de flux ni réglages OAuth GitHub/Google trouvés dans ce checkout. Ne pas promettre OAuth en production sans implémentation et vérification séparées.
- Aucun nouveau service AWS n’a été créé ; aucun commit n’a été fait.
- `git diff --check` ne signale pas d’erreur d’espacement. La configuration Compose fusionnée est valide sous Docker Compose v2.40 ; aucune suite de tests applicatifs n’a été lancée dans cette phase.
- L’IP SSH `/32` a été enregistrée dans le fichier Terraform local ignoré par Git.
- L’IP élastique et le volume EBS peuvent continuer à coûter même lorsque l’instance est arrêtée. L’instance elle-même est stoppée à la fin de session du lab et redémarrée à la session suivante.

## Erreurs rencontrées

- `terraform` n’était pas reconnu dans le processus PowerShell déjà ouvert après son installation : le chemin d’installation Winget est utilisé explicitement dans cette session. Un nouveau terminal devrait prendre le PATH mis à jour.
- AWS CLI a été installé pour l’utilisateur, mais son dossier n’est pas encore dans le PATH du processus PowerShell déjà ouvert ; l’exécutable utilisateur se trouve sous `%LOCALAPPDATA%\Programs\Amazon\AWSCLIV2\aws.exe`.
- Le premier profil temporaire échouait car son jeton de session était incomplet. Il a été remplacé et l’identité AWS a ensuite été vérifiée avec succès ; aucune valeur de credential n’a été journalisée.
- Terraform a rejeté une apostrophe dans une description de règle Security Group. La description a été reformulée et le plan a ensuite réussi.
- La lecture IAM `GetRole` est refusée par les restrictions du Learner Lab ; aucune tentative de modification IAM n’a été faite.

## Phase 3 — Premier déploiement de démonstration

- Transféré l’archive du commit local `a31051e` et les changements locaux nécessaires, sans inclure `.env`, clés SSH, identifiants AWS, état Terraform, variables Terraform ni fichiers de plan.
- Répertoire actif sur l’EC2 : `/home/ubuntu/codepulse-demo-a31051e-r1`.
- Généré le `.env` directement sur l’instance avec des secrets aléatoires ; aucune valeur n’a été affichée ou copiée dans ce journal.
- Construit et démarré les services avec `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`.
- Vérification finale : backend, base PostgreSQL, frontend, proxy Nginx, Redis et worker Celery sont `running` et `healthy`.
- Vérification HTTP depuis l’extérieur : `/_health` et `/login` répondent tous deux avec le code 200 sur l’IP élastique `18.233.49.99`.
- HTTPS et domaine ne sont pas configurés. Les cookies Secure et la redirection HTTPS sont désactivés pour cette démo HTTP ; ne pas utiliser de mots de passe réemployés et arrêter l’instance hors démonstration.
- `SANDBOX_ENABLED=false`. OAuth Google/GitHub n’a pas été validé. Les rapports et l’analyse statique restent à vérifier dans le navigateur ; une réponse HTTP 200 confirme uniquement que les routes web sont accessibles.
- L’assistant IA nécessite une configuration de fournisseur valide côté serveur ; il n’est pas déclaré fonctionnel par ce déploiement.
- Les workflows CI n’ont pas été modifiés. Aucun changement n’a été poussé vers GitHub.

## Phase A — Préparation de la branche de déploiement

- Audit en lecture seule : `a31051e` est sur `feature-y`; `66e85a6` est inclus dans `feat/oauth-github-import`, dont la pointe distante est `887097a`.
- La page de connexion de `887097a` contient email/mot de passe et des boutons Google/GitHub conditionnels ; aucune mention GitLab, Facebook ou « Soon » dans ses composants. Les modèles `OAuthIdentity`, `OAuthTransaction`, `OAuthLoginGrant` et la migration `0002_oauth_identity_transaction_grant.py` sont présents.
- Les exécutions GitHub Actions du commit exact `887097a` pour `push` et `pull_request` sont réussies (run 49163903408 et run 49165373836).
- Créé le worktree local `../CodePulse-deploy-aws-demo`, branche `deploy/aws-demo` depuis `feat/oauth-github-import`. La copie `feature-y` et ses changements locaux restent intacts.
- Porté les protections Terraform de `.gitignore`, le réglage des cookies Secure configurable pour HTTP de démonstration, et le proxy Nginx de phase 2 en conservant les migrations, `collectstatic`, et le runtime worker déjà présents dans la branche OAuth.
- À la clôture de la Phase A, la branche était préparée et non déployée. Le déploiement est documenté dans la Phase B ci-dessous.

## Phase B — Redéploiement de la version OAuth

- Erreur de version de départ : le premier paquet avait été construit depuis `HEAD` de `feature-y` (`a31051e`), au lieu de la branche contenant OAuth et l’import GitHub. La page servie était donc ancienne. Correction : préparer `deploy/aws-demo` depuis `feat/oauth-github-import`, puis transférer explicitement le commit `7641b6d`.
- Conservation de l’ancien code à `/home/ubuntu/codepulse-demo-a31051e-r1` pour le retour arrière. Le nouveau code se trouve dans `/home/ubuntu/codepulse-demo-7641b6d`; son `.env` est un lien vers le fichier de l’ancien répertoire afin de ne pas en faire une copie.
- Sauvegarde PostgreSQL créée et vérifiée avec `pg_dump -Fc`, hors du dépôt : `/home/ubuntu/codepulse-backups/pre-7641b6d-20261214T123837Z.dump` (permissions `600`).
- Le `.env` existant a été conservé; seules les variables de configuration nécessaires ont été ajoutées ou ajustées. `GITHUB_TOKEN_ENCRYPTION_KEY` a été générée aléatoirement sur le serveur sans affichage. Aucun identifiant client OAuth ni clé API d’assistant n’a été ajouté.
- Plan de migration vérifié avant application : création de `OAuthIdentity`, `OAuthTransaction` et `OAuthLoginGrant`, ajout de deux champs source et ajustement du choix `source_type`. Aucune opération de suppression ou de perte de données n’est prévue. Les migrations `accounts.0002_oauth_identity_transaction_grant` et `projects.0004_project_github_source` ont réussi.
- Déploiement effectué avec `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`. Aucun volume n’a été supprimé. Les volumes existants `codepulse-dev_postgres_data` et `codepulse-dev_redis_data` ont été conservés.
- Vérification : backend, PostgreSQL, frontend, proxy, Redis et worker sont `running/healthy`; `/api/health/ready/` et `/login` répondent HTTP 200 depuis l’extérieur.
- OAuth : l’API indique Google et GitHub non configurés, comme prévu avant la Phase C. Le bouton Google est désactivé et l’interface explique que les identifiants OAuth ne sont pas configurés. L’import privé est disponible côté serveur grâce à la clé de chiffrement, mais les identifiants GitHub et les tests OAuth/import restent à faire en Phase C.
- Sandbox maintenue désactivée. La clé d’assistant est restée vide; aucune réponse IA n’a été testée. Aucun push GitHub n’a été effectué.

## Phase C — OAuth GitHub et assistant Groq

- L’OAuth App GitHub de démonstration, distincte de l’application locale, a été créée avec la page d’accueil `http://18.233.49.99` et le callback `http://18.233.49.99/api/auth/github/callback/` (slash final). La connexion a réussi avec les seules permissions affichées : profil et adresse e-mail en lecture seule; aucun accès aux dépôts privés n’a été autorisé.
- Google reste désactivé et non fait : aucun identifiant Google n’a été configuré; HTTPS et domaine ne sont pas disponibles pour cette démo.
- Les identifiants GitHub et la clé Groq ont été saisis par la propriétaire au moyen d’invites masquées sur l’EC2. Le `.env` n’a pas été affiché. Assistant configuré avec `openai_compatible`, l’endpoint Groq et `openai/gpt-oss-120b`.
- Raison du changement de modèle : `llama-3.3-70b-versatile` a été retiré des offres Groq gratuites/développeur le 16 août 2026; Groq recommande notamment `openai/gpt-oss-120b` comme remplacement. Référence : https://console.groq.com/docs/deprecations.
- Après chargement de la configuration, backend, worker et proxy ont été redémarrés; aucun volume n’a été touché. Les six services Compose sont healthy, `/api/health/ready/` répond `ok`, `/login` répond HTTP 200. L’API indique `github=true`, `google=false`.
- Test fonctionnel réussi : connexion GitHub, puis import du dépôt public `yosrakaroui/CodePulse` sur sa branche par défaut `feature-y`; l’import a créé un projet de 435 fichiers analysables.
- Analyse terminée en 21 s : 435 fichiers, 192 findings, résultats tronqués par les limites backend. Radon : 93; heuristiques JavaScript/TypeScript : 2; AST Python : 0; détecteur de secrets : 97. Les analyseurs sandbox Semgrep/ESLint ne sont pas exécutés, car `SANDBOX_ENABLED=false`.
- Test Groq : une réponse a été reçue. Sa fiabilité factuelle n’est pas validée : elle annonçait 192 findings au total mais 212 high et 172 medium, et avançait des lignes de fichiers non recoupées. Ne pas présenter ces chiffres ou emplacements comme des faits; les findings restent heuristiques à vérifier.
- Limites « non fait » : Google OAuth, accès/import de dépôts privés, exécution de la sandbox, HTTPS/domaine, CD GitHub et validation de l’exactitude des réponses de l’assistant. Le callback OAuth et le site public sont en HTTP; réserver cette configuration à la démonstration et ne pas y autoriser de dépôts privés.
- « À retenir pour le jury » : l’authentification GitHub, l’import public, l’analyse statique et l’appel Groq ont fonctionné. Les alertes sont heuristiques et les réponses IA peuvent être inexactes; elles doivent être vérifiées avant toute conclusion.
- Question probable : « Peut-on faire confiance aux conclusions de l’assistant IA ? » Réponse : « Non comme source de vérité. L’assistant aide à interpréter les informations, mais cette réponse contenait des nombres contradictoires; je vérifie chaque conclusion dans les résultats d’analyse. »

## Phase E — Préparation du CD GitHub Actions

- Ajouté `.github/workflows/deploy.yml` sur `deploy/aws-demo`. Le workflow se déclenche sur un push à cette branche ou par `workflow_dispatch`; il attend le succès de la CI sur le même commit. Le job référence l’environnement GitHub `production` avec l’URL `http://18.233.49.99`.
- Le workflow a été poussé sur `deploy/aws-demo` et exécuté avec succès pour le commit `a77898d8b523ae5f179796f925d4e8cdb71d8337` : CI run `49377764177`, CD run `49377764498`. Le déploiement GitHub `production` `8546917233` a le statut `success` et l’URL `http://18.233.49.99`.
- Le déploiement utilise les secrets d’environnement `EC2_HOST`, `EC2_USER`, `EC2_SSH_KEY` et `EC2_KNOWN_HOSTS`. La dernière valeur épingle la clé d’hôte vérifiée de l’EC2 afin d’éviter une connexion SSH qui accepterait n’importe quel serveur.
- Créé le compte Linux non-root `codepulse-deploy`, verrouillé pour l’authentification par mot de passe, avec une clé dédiée protégée par l’option SSH `restrict`. La clé privée se trouve localement sous `~/.ssh/codepulse-deploy`; elle n’est ni commise ni affichée. Le test SSH avec cette clé a réussi.
- Conservé intact le `.env` déjà utilisé et installé une copie protégée en mode `600` sous `/home/codepulse-deploy/.config/codepulse/.env`, hors des répertoires Git. Aucun contenu de secret n’a été affiché.
- Le compte de déploiement n’appartient pas au groupe `docker` (qui donnerait des privilèges proches de root). Le script root-owned `infra/aws-demo/deploy-release.sh` est installé en `/usr/local/sbin/codepulse-deploy`; sudoers ne permet à ce compte d’appeler que ce script. Le script n’accepte qu’un SHA Git de 40 caractères hexadécimaux et un appel de test invalide a été refusé sans déployer.
- La clé d’hôte SSH ED25519 a été comparée à celle présentée par la session SSH déjà vérifiée; son empreinte est `SHA256:l70qxz5NduA4i/+8A7876JZlhMuZh9ygCrY9MlgA8fw`. Elle est prête à former `EC2_KNOWN_HOSTS`.
- Pour préparer le compte, la règle SSH `0.0.0.0/0` a été ajoutée temporairement au groupe `sg-04dd42f36c7f1c045`, puis retirée. La règle SSH d’origine limitée à `/32` est rétablie. Le port devra être rouvert temporairement pendant un run GitHub-hosted, puis refermé.
- Chaque commit sera conservé dans un dossier de version sous `~/codepulse-deploy/releases/`; le workflow appelle le script contrôlé, qui vérifie Compose, construit/démarre avec les deux fichiers et applique les migrations. Aucun volume n’est supprimé.
- Le contrôle final interroge `/api/health/ready/` jusqu’à trois minutes et exige HTTP 200 avec `status: ok`. En cas d’échec, le job s’arrête sans imprimer le corps de réponse ni les logs applicatifs.
- Les quatre secrets d’environnement GitHub étaient présents; l’étape SSH les a chargés et le run a réussi sans les afficher. Le groupe de sécurité n’est pas ouvert à tout Internet actuellement. Le port 22 a été ouvert pour le run puis la règle `0.0.0.0/0` a été retirée; la règle `/32` initiale reste active. Le workflow ne modifie pas le groupe de sécurité AWS.
- Après le déploiement, les six services Compose (`backend`, `db`, `frontend`, `proxy`, `redis`, `worker`) étaient `healthy`. Les contrôles depuis le poste ont confirmé HTTP 200 pour `/api/health/ready/` et `/login`.
- Pour obtenir le bouton `Run workflow` dans l’onglet Actions, GitHub demande que le fichier soit aussi présent sur la branche par défaut `feature-y`. La première validation peut se faire par le déclencheur `push` sur `deploy/aws-demo`; la copie sur la branche par défaut reste à décider.
- Ligne par ligne : `on` limite le déclenchement à la branche de déploiement et au lancement manuel; `permissions` autorise la lecture du dépôt et des exécutions CI seulement; `concurrency` empêche deux mises à jour simultanées; `environment` associe le run à `production` et son URL; la première étape attend une CI réussie pour le commit exact; l’étape SSH écrit la clé privée temporaire avec permissions restreintes et charge la clé d’hôte épinglée; l’étape de déploiement refuse toute autre branche, récupère le commit exact, vérifie la configuration Compose, construit et démarre les services, applique les migrations et attend la santé de l’API; la dernière étape efface les fichiers SSH temporaires même si le job échoue.
- `À retenir pour le jury` : la CI contrôle le code, tandis que le CD met à jour l’instance après un push validé sur la branche de déploiement. Les secrets SSH restent dans l’environnement GitHub; un compte non-root n’a accès qu’au script de déploiement contrôlé, et le contrôle de santé empêche de déclarer le déploiement réussi si l’API ne répond pas correctement.
- Question probable : « Pourquoi ne pas ouvrir SSH à tout Internet en permanence ? » Réponse : « Le port 22 augmente la surface d’attaque. Pour cette démo, je n’ouvrirai l’accès que dans une fenêtre courte avec une clé dédiée, un compte non-root et une clé d’hôte vérifiée, puis je refermerai le port. Une option plus sûre est SSM, mais elle dépend des permissions Learner Lab qui ne sont pas encore disponibles. »
