# Runbook — démonstration CodePulse sur AWS Learner Lab

L’instance répond sur [http://18.233.49.99](http://18.233.49.99) avec le commit `7641b6d` de `deploy/aws-demo`. L’ancien code `a31051e` est conservé pour un retour arrière. Accès HTTP par IP, sans domaine ni HTTPS. Connexion GitHub et assistant Groq configurés; Google et sandbox désactivés.

## Schéma

```mermaid
flowchart LR
    Browser[Navigateur du jury] -->|HTTP :80| SG[Groupe de sécurité]
    SSH[Votre IP uniquement] -->|SSH :22| SG
    SG --> EC2[EC2 Ubuntu 24.04<br/>IP élastique]
    EC2 --> Proxy[Reverse proxy<br/>Nginx]
    Proxy --> Frontend[Frontend React]
    Proxy --> Backend[Django REST / Gunicorn]
    Backend --> DB[(PostgreSQL<br/>sur le volume EC2)]
    Backend --> Redis[(Redis<br/>sur l’instance)]
    Worker[Celery worker] --> Redis
    Worker --> DB
```

## Démarrer pour une démonstration

Depuis PowerShell, à la racine du dépôt :

```powershell
$instanceId = & terraform -chdir=infra/aws-demo output -raw instance_id
aws --profile codepulse-lab --region us-east-1 ec2 start-instances --instance-ids $instanceId
```

L’instance du Learner Lab peut être arrêtée à la fin d’une session. Si les identifiants temporaires ont expiré, récupérez-en de nouveaux dans AWS Details et remplacez le profil local avant la commande.

## Vérifier

Récupérez l’adresse IP élastique et connectez-vous en SSH :

```powershell
$ip = & terraform -chdir=infra/aws-demo output -raw elastic_ip
ssh -i "$HOME\.ssh\labsuser.pem" "ubuntu@$ip"
```

Sur le serveur, `sudo systemctl is-active docker` vérifie Docker. Pour vérifier l’application :

```bash
cd /home/ubuntu/codepulse-demo-7641b6d
docker compose -f docker-compose.yml -f docker-compose.prod.yml ps
curl -fsS http://localhost/api/health/ready/
curl -fsS -o /dev/null -w '%{http_code}\n' http://localhost/login
```

## Redéployer

Le commit `7641b6d` est déployé manuellement. Aucun workflow CD n’est configuré à ce stade. Pour revenir au code conservé `a31051e`, exécuter sur le serveur :

```bash
cd /home/ubuntu/codepulse-demo-a31051e-r1
docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build
```

Cette commande réutilise le `.env` et les volumes PostgreSQL/Redis existants; ne pas ajouter `down -v`. Sauvegarde PostgreSQL prise avant la mise à jour : `/home/ubuntu/codepulse-backups/pre-7641b6d-20261214T123837Z.dump`.

## Configuration HTTP pour la démonstration

- Le `.env` existant est conservé sur le serveur, hors du dépôt, avec permissions restreintes; le répertoire actif partage ce fichier par lien symbolique. Ne jamais le copier dans Git ni le coller dans le chat.
- Utiliser l’IP élastique dans `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS=http://<IP>`, `CORS_ALLOWED_ORIGINS=http://<IP>` et `VITE_API_URL=http://<IP>/api`.
- `DJANGO_SECRET_KEY` et `POSTGRES_PASSWORD` sont déjà configurés sur l’instance. Les réglages AWS en HTTP fixent `DJANGO_SECURE_SSL_REDIRECT=false`, `DJANGO_HSTS_SECONDS=0`, `DJANGO_SESSION_COOKIE_SECURE=false`, `DJANGO_CSRF_COOKIE_SECURE=false` et `SANDBOX_ENABLED=false`.
- Le trafic HTTP public n’est pas chiffré. Ne pas utiliser un mot de passe réutilisé ailleurs et ne pas conserver l’application exposée après la démo.
- L’OAuth GitHub de démonstration utilise `http://18.233.49.99/api/auth/github/callback/`. La connexion a été testée avec profil/e-mail en lecture seule; n’autoriser aucun scope `repo` ni accès aux dépôts privés sur HTTP.
- Google OAuth est non fait et reste désactivé. Son activation attend HTTPS et un nom de domaine.
- L’assistant utilise Groq via `openai_compatible`, modèle `openai/gpt-oss-120b`. La clé API reste uniquement dans le `.env` serveur.
- L’assistant a répondu, mais la réponse de test comportait des nombres contradictoires (192 findings totaux contre 212 high et 172 medium). Vérifier dans les pages Security/Code Smells/Reports avant de reprendre une affirmation de l’assistant.

## Arrêter entre les démonstrations

```powershell
$instanceId = & terraform -chdir=infra/aws-demo output -raw instance_id
aws --profile codepulse-lab --region us-east-1 ec2 stop-instances --instance-ids $instanceId
```

L’arrêt réduit le coût de calcul EC2, mais le volume EBS et l’IP élastique peuvent continuer à coûter.

## Tout arrêter / supprimer

- Arrêter l’instance EC2 entre les démonstrations pour limiter le coût de calcul.
- Le volume EBS et l’IP élastique peuvent continuer à coûter lorsque l’instance est arrêtée.
- La suppression des ressources n’est pas automatisée et exige une instruction explicite de la propriétaire.
- Ne jamais supprimer une ressource sans accord explicite.

## Limites connues

- HTTP seulement ; pas de domaine ni HTTPS pour cette démonstration.
- OAuth GitHub : parcours de connexion testé en HTTP, avec accès profil/e-mail seulement. Le callback HTTP expose les données de retour OAuth sans chiffrement; cette configuration est réservée à une démonstration temporaire.
- Google OAuth : non fait, désactivé faute de HTTPS et de domaine.
- Dépôt privé : ne pas autoriser l’accès pendant la démonstration; seul l’import public a été testé.
- Assistant Groq : une réponse a été reçue, mais sa justesse n’est pas garantie; confronter ses affirmations aux findings stockés.
- Sandbox : désactivée initialement, car elle donne accès au socket Docker et doit être traitée séparément.
- Base PostgreSQL locale à l’instance ; pas de RDS ni de haute disponibilité.
- Déploiement GitHub Actions / CD : optionnel, à évaluer après le déploiement manuel et selon les limites IAM du lab.

## À retenir pour le jury

La connexion GitHub, l’import d’un dépôt public, l’analyse statique et l’appel à l’assistant Groq ont fonctionné. Les findings sont des motifs heuristiques et l’assistant peut se tromper : ses réponses doivent être comparées aux résultats vérifiables de l’application.

**Question probable :** « Peut-on considérer la réponse de l’IA comme une preuve de vulnérabilité ? »

**Réponse :** « Non. Elle sert d’aide à la lecture, pas de preuve. Je vérifie les sévérités, fichiers et lignes dans les résultats de l’analyse, car l’assistant peut produire des informations inexactes. »
