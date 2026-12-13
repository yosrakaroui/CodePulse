from __future__ import annotations

import logging

from celery import current_app
from django.conf import settings
from django.core.cache import cache

from testing.services.sandbox import SandboxStatus, sandbox_status

logger = logging.getLogger("codepulse.testing")
CACHE_SECONDS = 10
WORKER_TIMEOUT_SECONDS = 5


def worker_sandbox_status(framework: str) -> SandboxStatus:
    """Ask the Celery worker that owns the Docker socket about its sandbox image."""
    if not settings.SANDBOX_ENABLED:
        return sandbox_status(framework)
    if getattr(settings, "TESTING", False) and getattr(
        getattr(current_app, "conf", None), "task_always_eager", False
    ):
        return sandbox_status(framework)

    cache_key = f"testing:sandbox-status:{framework}"
    try:
        cached = cache.get(cache_key)
        if cached:
            return SandboxStatus(**cached)
    except Exception as exc:  # Redis is an optional cache for this probe.
        logger.debug("Lecture du cache sandbox impossible (%s)", type(exc).__name__)

    result = None
    try:
        result = current_app.send_task(
            "testing.check_sandbox_status",
            args=[framework],
        )
        payload = result.get(timeout=WORKER_TIMEOUT_SECONDS)
        status = SandboxStatus(**payload)
    except Exception as exc:
        logger.warning("Vérification sandbox du worker impossible (%s)", type(exc).__name__)
        status = SandboxStatus(framework, False, "worker_unavailable", "")
    finally:
        if result is not None:
            try:
                result.forget()
            except Exception as exc:
                logger.debug("Nettoyage de la réponse sandbox impossible (%s)", type(exc).__name__)

    try:
        cache.set(
            cache_key,
            {
                "framework": status.framework,
                "available": status.available,
                "reason": status.reason,
                "image": status.image,
            },
            CACHE_SECONDS,
        )
    except Exception as exc:
        logger.debug("Écriture du cache sandbox impossible (%s)", type(exc).__name__)
    return status


def worker_sandbox_image_status(analyzer: str, image: str) -> SandboxStatus:
    if not settings.SANDBOX_ENABLED:
        return SandboxStatus(analyzer, False, "sandbox_disabled", image)
    if getattr(settings, "TESTING", False) and getattr(
        getattr(current_app, "conf", None), "task_always_eager", False
    ):
        from testing.services.sandbox import sandbox_image_status

        return sandbox_image_status(image, analyzer)

    cache_key = f"testing:sandbox-image-status:{analyzer}:{image}"
    try:
        cached = cache.get(cache_key)
        if cached:
            return SandboxStatus(**cached)
    except Exception as exc:
        logger.debug("Lecture du cache sandbox impossible (%s)", type(exc).__name__)

    result = None
    try:
        result = current_app.send_task(
            "testing.check_sandbox_image_status",
            args=[analyzer, image],
        )
        status = SandboxStatus(**result.get(timeout=WORKER_TIMEOUT_SECONDS))
    except Exception as exc:
        logger.warning("Vérification image sandbox impossible (%s)", type(exc).__name__)
        status = SandboxStatus(analyzer, False, "worker_unavailable", image)
    finally:
        if result is not None:
            try:
                result.forget()
            except Exception as exc:
                logger.debug("Nettoyage de la réponse sandbox impossible (%s)", type(exc).__name__)

    try:
        cache.set(
            cache_key,
            {
                "framework": status.framework,
                "available": status.available,
                "reason": status.reason,
                "image": status.image,
            },
            CACHE_SECONDS,
        )
    except Exception as exc:
        logger.debug("Écriture du cache sandbox impossible (%s)", type(exc).__name__)
    return status
