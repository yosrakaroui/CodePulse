# OAuth Google/GitHub et import GitHub

Ce guide configure les connexions Google et GitHub et l'import de dépôts GitHub dans CodePulse.
Les identifiants restent dans le fichier local `.env` ou dans le gestionnaire de secrets de l'hébergeur.
Ne les collez jamais dans une issue, un commit ou une capture d'écran.

## URLs de callback OAuth

Dans la console Google Cloud, ajoutez l'URL de redirection autorisée :

- Local : `http://localhost:8001/api/auth/google/callback/`
- Production : `https://<DOMAINE_BACKEND>/api/auth/google/callback/`

Dans les paramètres du GitHub OAuth App, définissez exactement une URL de callback à la fois :

- Local : `http://localhost:8001/api/auth/github/callback/`
- Production : `https://<DOMAINE_BACKEND>/api/auth/github/callback/`

Remplacez `<DOMAINE_BACKEND>` par le domaine HTTPS réel de l'API. L'application renvoie ensuite le navigateur vers `FRONTEND_URL`, et échange un code temporaire sur `/oauth/callback`.
Le callback OAuth reste sur le backend ; ne configurez pas l'URL du frontend comme callback fournisseur.

## Variables d'environnement

Ajoutez ces paramètres au `.env` à la racine du dépôt pour le développement local. Les valeurs sont volontairement vides dans `.env.example` :

```dotenv
GOOGLE_OAUTH_CLIENT_ID=
GOOGLE_OAUTH_CLIENT_SECRET=
GITHUB_OAUTH_CLIENT_ID=
GITHUB_OAUTH_CLIENT_SECRET=
OAUTH_REDIRECT_BASE_URL=http://localhost:8001
FRONTEND_URL=http://localhost:5174
GITHUB_TOKEN_ENCRYPTION_KEY=
OAUTH_HTTP_TIMEOUT_SECONDS=10
OAUTH_COOKIE_SECURE=false
THROTTLE_OAUTH=20/hour
THROTTLE_GITHUB_REPO_LIST=120/hour
MAX_SOURCE_FILES=2000
MAX_SOURCE_BYTES=20971520
GITHUB_ARCHIVE_MAX_BYTES=26214400
GITHUB_IMPORT_TIMEOUT_SECONDS=30
```

`GITHUB_TOKEN_ENCRYPTION_KEY` doit être une valeur aléatoire longue et stable, différente de `DJANGO_SECRET_KEY`. Une valeur locale peut être générée sans l'afficher dans un terminal partagé avec :

```powershell
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Copiez le résultat directement dans `.env`; ne le communiquez pas ici. Dans un environnement HTTPS, réglez `OAUTH_COOKIE_SECURE=true`.

Les boutons non configurés sont désactivés. Les identifiants OAuth ne sont pas requis pour continuer à utiliser l'authentification e-mail/mot de passe.

## Créer les applications OAuth

### Google

1. Dans Google Cloud Console, configurez l'écran de consentement OAuth.
2. Créez un client OAuth de type application Web.
3. Ajoutez l'URI de redirection Google local ci-dessus (et l'URI de production une fois son domaine connu).
4. Copiez l'identifiant et le secret du client dans les deux variables `GOOGLE_OAUTH_*` de `.env`.

CodePulse demande uniquement `openid email profile` et utilise PKCE.

### GitHub

1. Dans GitHub, ouvrez **Settings → Developer settings → OAuth Apps** puis créez une OAuth App.
2. Renseignez la page d'accueil du frontend et le callback GitHub exact ci-dessus.
3. Copiez le Client ID et générez un Client Secret dans les deux variables `GITHUB_OAUTH_*` de `.env`.

La connexion courante demande `read:user user:email`. Le scope `repo` n'est demandé que lorsque l'utilisateur clique sur « Autoriser l'accès à mes dépôts privés ».
Le jeton de dépôt privé est chiffré en base avec `GITHUB_TOKEN_ENCRYPTION_KEY`, n'est jamais renvoyé au navigateur et peut être révoqué/déconnecté depuis l'API.

## Utilisation et limites

- Les dépôts publics peuvent être importés par URL sans connexion GitHub.
- La liste GitHub connectée affiche jusqu'à 100 dépôts récents. Le champ de recherche filtre cette liste côté navigateur.
- Les dépôts privés nécessitent le consentement `repo`.
- Seules les URL `https://github.com/owner/repo` sont acceptées. Les téléchargements ont un timeout, une taille d'archive maximale de 25 Mio, puis les mêmes limites de sources que le ZIP : 2 000 entrées et 20 Mio de source décompressée.
- Les archives sont lues sans exécuter le projet ; les protections ZIP existantes rejettent zip-slip, symlinks et fichiers spéciaux.
- Un projet GitHub peut être mis à jour par « Réimporter / mettre à jour ».
- La révocation distante requiert Client ID et Client Secret GitHub. La déconnexion efface toujours le jeton chiffré local.

## Capture de l'écran de connexion

Les boutons restent désactivés tant que les identifiants OAuth ne sont pas fournis :

![Écran de connexion avec Google et GitHub uniquement](screenshots/01-connexion-google-github.png)

## Démarrer en local

```powershell
docker compose up -d --build
docker compose exec backend python manage.py migrate
```

Frontend : `http://localhost:5174`. API : `http://localhost:8001/api/health/ready/`.
