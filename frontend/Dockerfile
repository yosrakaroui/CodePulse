# syntax=docker/dockerfile:1.7

# Étape 1 : installe les dépendances à partir du lockfile npm.
FROM node:24.24.0-alpine3.24 AS dependencies

WORKDIR /app

COPY package.json package-lock.json ./

RUN npm ci --no-audit --no-fund


# Étape 2 : construit l'application pour qu'elle tourne avec Node.js.
FROM dependencies AS builder

ENV NITRO_PRESET=node_server

# L'URL est intégrée au frontend pendant la construction.
# Cette valeur convient au Compose local ; on pourra la remplacer pour la production.
ARG VITE_API_URL=http://localhost:8000/api
ENV VITE_API_URL=${VITE_API_URL}

COPY . .

RUN npm run build


# Étape 3 : ne garde que le serveur construit pour exécuter l'application.
FROM node:24.24.0-alpine3.24 AS runtime

ENV NODE_ENV=production
ENV NITRO_HOST=0.0.0.0
ENV NITRO_PORT=8080
ENV PORT=8080

WORKDIR /app

RUN apk upgrade --no-cache \
    && rm -rf /usr/local/lib/node_modules/npm /usr/local/bin/npm /usr/local/bin/npx

COPY --from=builder --chown=node:node /app/.output ./.output

# L'utilisateur node est fourni par l'image officielle Node.
USER node

EXPOSE 8080

# Vérifie que la page de connexion répond.
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD node -e "fetch('http://127.0.0.1:8080/login').then(r => process.exit(r.status < 500 ? 0 : 1)).catch(() => process.exit(1))"

CMD ["node", ".output/server/index.mjs"]
