from __future__ import annotations

import logging

import redis
from django.conf import settings
from django.db import connection

from testing.services.worker_status import worker_sandbox_status

logger = logging.getLogger("codepulse.health")


def check_database() -> dict[str, str]:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
            cursor.fetchone()
        return {"status": "ok"}
    except Exception as exc:
        logger.warning("Health check base de données en échec: %s", type(exc).__name__)
        return {"status": "unavailable"}


def check_redis() -> dict[str, str]:
    url = settings.CELERY_BROKER_URL
    if not url.startswith(("redis://", "rediss://")):
        return {"status": "not_configured"}
    client = None
    try:
        client = redis.Redis.from_url(
            url, socket_connect_timeout=1.5, socket_timeout=1.5, decode_responses=True
        )
        client.ping()
        return {"status": "ok"}
    except Exception as exc:
        logger.warning("Health check Redis en échec: %s", type(exc).__name__)
        return {"status": "unavailable"}
    finally:
        if client is not None:
            try:
                client.close()
            except Exception as exc:
                logger.debug("Fermeture du client Redis impossible: %s", type(exc).__name__)


def check_sandbox() -> dict[str, str]:
    if not settings.SANDBOX_ENABLED:
        return {"status": "not_configured"}
    python_status = worker_sandbox_status("pytest")
    node_status = worker_sandbox_status("vitest")
    if python_status.available and node_status.available:
        return {"status": "ok"}
    return {"status": "unavailable"}


def readiness() -> dict[str, object]:
    checks = {
        "database": check_database(),
        "redis": check_redis(),
        "sandbox": check_sandbox(),
    }
    ready = (
        checks["database"]["status"] == "ok"
        and checks["redis"]["status"] == "ok"
        and checks["sandbox"]["status"] in {"ok", "not_configured"}
    )
    return {
        "status": "ok" if ready else "degraded",
        "checks": checks,
        "version": settings.APP_VERSION,
    }
