FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir \
    pytest==9.1.1 \
    pytest-cov==7.1.0 \
    semgrep==1.182.1
RUN pip install --no-cache-dir --upgrade mcp==1.30.0

RUN useradd --create-home --uid 1000 --user-group sandbox

RUN mkdir -p /workspace /opt/codepulse/semgrep \
    && chmod 0777 /workspace \
    && chmod 0755 /opt/codepulse/semgrep

COPY semgrep/rules.yml /opt/codepulse/semgrep/rules.yml
RUN chmod 0644 /opt/codepulse/semgrep/rules.yml

COPY entrypoint.sh /usr/local/bin/codepulse-sandbox-entrypoint
RUN chmod 0755 /usr/local/bin/codepulse-sandbox-entrypoint

USER 1000:1000
WORKDIR /workspace
ENTRYPOINT ["/usr/local/bin/codepulse-sandbox-entrypoint"]
CMD ["python", "-m", "pytest", "--version"]
