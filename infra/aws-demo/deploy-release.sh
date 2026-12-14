#!/usr/bin/env bash
set -euo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  echo "Ce script doit être lancé par sudo." >&2
  exit 1
fi

if [[ "$#" -ne 1 || ! "$1" =~ ^[0-9a-f]{40}$ ]]; then
  echo "Un seul identifiant de commit Git valide est requis." >&2
  exit 2
fi

DEPLOY_SHA="$1"
APP_ROOT="/home/codepulse-deploy/codepulse-deploy"
RELEASES="$APP_ROOT/releases"
CONFIG_ENV="/home/codepulse-deploy/.config/codepulse/.env"
RELEASE="$RELEASES/$DEPLOY_SHA"

if [[ ! -r "$CONFIG_ENV" ]]; then
  echo "Configuration .env absente ou illisible." >&2
  exit 1
fi

install -d -o root -g root -m 755 "$RELEASES"
if [[ ! -d "$RELEASE/.git" ]]; then
  git clone --quiet --no-checkout --branch deploy/aws-demo --single-branch \
    https://github.com/yosrakaroui/CodePulse.git "$RELEASE"
fi
git -C "$RELEASE" fetch --quiet --depth 1 origin "$DEPLOY_SHA"
git -C "$RELEASE" checkout --quiet --detach "$DEPLOY_SHA"

ACTUAL_SHA="$(git -C "$RELEASE" rev-parse HEAD)"
if [[ "$ACTUAL_SHA" != "$DEPLOY_SHA" ]]; then
  echo "Le code préparé ne correspond pas au commit demandé." >&2
  exit 1
fi

ln -sfn "$CONFIG_ENV" "$RELEASE/.env"
cd "$RELEASE"
COMPOSE=(docker compose -f docker-compose.yml -f docker-compose.prod.yml)
"${COMPOSE[@]}" config -q
"${COMPOSE[@]}" up -d --build
"${COMPOSE[@]}" exec -T backend python manage.py migrate --noinput

ready=false
for attempt in $(seq 1 18); do
  if python3 - <<'PY'
import json
import urllib.request

try:
    with urllib.request.urlopen("http://127.0.0.1/api/health/ready/", timeout=5) as response:
        ready = response.status == 200 and json.load(response).get("status") == "ok"
except Exception:
    ready = False
raise SystemExit(0 if ready else 1)
PY
  then
    ready=true
    break
  fi
  sleep 5
done

if [[ "$ready" != true ]]; then
  echo "Échec du contrôle /api/health/ready/ après 3 minutes." >&2
  "${COMPOSE[@]}" ps --format table
  exit 1
fi

echo "Déploiement et contrôle de santé réussis."
