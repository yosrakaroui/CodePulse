from __future__ import annotations

import logging

import redis
from django.conf import settings
from django.db import connection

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


def readiness() -> dict[str, object]:
    checks = {"database": check_database(), "redis": check_redis()}
    ready = all(check["status"] == "ok" for check in checks.values())
    return {
        "status": "ok" if ready else "degraded",
        "checks": checks,
        "version": settings.APP_VERSION,
    }
