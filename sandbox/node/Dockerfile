FROM node:22-slim

ENV NODE_ENV=test \
    NPM_CONFIG_UPDATE_NOTIFIER=false \
    NPM_CONFIG_FUND=false

RUN npm install --global jest@29.7.0 vitest@3.2.4 eslint@10.13.0 \
    && npm cache clean --force \
    && mv /usr/local/bin/jest /usr/local/bin/jest-real

RUN mkdir -p /workspace /opt/codepulse/eslint \
    && chmod 0777 /workspace \
    && chmod 0755 /opt/codepulse/eslint

COPY eslint/eslint.config.mjs /opt/codepulse/eslint/eslint.config.mjs
RUN chmod 0644 /opt/codepulse/eslint/eslint.config.mjs

COPY entrypoint.sh /usr/local/bin/codepulse-sandbox-entrypoint
COPY jest-wrapper.sh /usr/local/bin/jest
RUN chmod 0755 /usr/local/bin/codepulse-sandbox-entrypoint /usr/local/bin/jest

USER 1000:1000
WORKDIR /workspace
ENTRYPOINT ["/usr/local/bin/codepulse-sandbox-entrypoint"]
CMD ["jest", "--version"]
