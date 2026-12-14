# Runbook — démonstration CodePulse sur AWS Learner Lab

L’instance répond encore sur [http://18.233.49.99](http://18.233.49.99) avec l’ancien commit `a31051e`. La branche `deploy/aws-demo` contient la version OAuth préparée, mais son redéploiement reste à faire. Accès HTTP par IP, sans domaine ni HTTPS. La sandbox est désactivée.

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

Sur le serveur, `sudo systemctl is-active docker` vérifie Docker. `docker compose ps` devra être exécuté dans le dossier de déploiement après la phase applicative.

## Redéployer

À compléter après validation du premier déploiement. Aucun workflow CD n’est configuré à ce stade.

## Configuration HTTP pour la démonstration

- Le fichier `.env` de production doit être créé directement sur l’instance, à la racine du dépôt, en partant de `.env.example`. Ne jamais le copier dans Git ni le coller dans le chat.
- Utiliser l’IP élastique dans `DJANGO_ALLOWED_HOSTS`, `DJANGO_CSRF_TRUSTED_ORIGINS=http://<IP>`, `CORS_ALLOWED_ORIGINS=http://<IP>` et `VITE_API_URL=http://<IP>/api`.
- Générer `DJANGO_SECRET_KEY` et `POSTGRES_PASSWORD` directement sur l’instance. Les réglages AWS en HTTP fixent `DJANGO_SECURE_SSL_REDIRECT=false`, `DJANGO_HSTS_SECONDS=0`, `DJANGO_SESSION_COOKIE_SECURE=false`, `DJANGO_CSRF_COOKIE_SECURE=false` et `SANDBOX_ENABLED=false`.
- Le trafic HTTP public n’est pas chiffré. Ne pas utiliser un mot de passe réutilisé ailleurs et ne pas conserver l’application exposée après la démo.
- Aucun flux OAuth GitHub/Google n’a été trouvé dans le checkout lors de l’audit. Vérifier l’implémentation avant toute configuration OAuth.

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
- GitHub OAuth en production et Google OAuth : non configurés dans cette phase.
- Sandbox : désactivée initialement, car elle donne accès au socket Docker et doit être traitée séparément.
- Base PostgreSQL locale à l’instance ; pas de RDS ni de haute disponibilité.
- Déploiement GitHub Actions / CD : optionnel, à évaluer après le déploiement manuel et selon les limites IAM du lab.
