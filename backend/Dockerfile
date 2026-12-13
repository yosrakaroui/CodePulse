# syntax=docker/dockerfile:1.7

# Étape de construction : installe les dépendances dans un environnement isolé.
FROM python:3.12.16-slim-bookworm AS builder

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="${VIRTUAL_ENV}/bin:${PATH}"

WORKDIR /build

RUN python -m venv "${VIRTUAL_ENV}"

# Copier d'abord ce fichier permet à Docker de réutiliser cette couche
# si les dépendances n'ont pas changé.
COPY requirements.txt .

RUN pip install --no-cache-dir -r requirements.txt


# Cette étape fournit la commande Docker au backend pour les fonctions sandbox.
FROM docker:29.10.2-cli-alpine3.25 AS docker-cli


# Image finale : elle ne récupère que l'environnement Python et l'application.
FROM python:3.12.16-slim-bookworm AS runtime

ENV VIRTUAL_ENV=/opt/venv
ENV PATH="${VIRTUAL_ENV}/bin:${PATH}"
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1

WORKDIR /app

# Applique les correctifs Debian disponibles au moment de la construction.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

# Le processus de l'application ne tourne pas avec les droits administrateur.
RUN addgroup --system --gid 10001 codepulse \
    && adduser --system --uid 10001 --ingroup codepulse --home /app codepulse \
    && mkdir -p /app/staticfiles \
    && chown codepulse:codepulse /app/staticfiles

COPY --from=builder /opt/venv /opt/venv
COPY --chown=codepulse:codepulse . .

USER 10001:10001

EXPOSE 8000

# Vérifie que Django répond sur son endpoint de vie.
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s --retries=3 \
    CMD python -c "import http.client,sys; c=http.client.HTTPConnection('127.0.0.1',8000,timeout=3); c.request('GET','/api/health/live/'); r=c.getresponse(); sys.exit(0 if r.status in (200,301) else 1)"

CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--access-logfile", "-"]

# Seul le worker local reçoit le client Docker ; les images backend de production
# restent sans client ni socket Docker.
FROM runtime AS worker-runtime

COPY --from=docker-cli /usr/local/bin/docker /usr/local/bin/docker
