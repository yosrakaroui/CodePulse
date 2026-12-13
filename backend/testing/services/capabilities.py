from __future__ import annotations

from django.conf import settings

from testing.services.frameworks import FRAMEWORKS, spec_for
from testing.services.worker_status import worker_sandbox_status

DISCLAIMER = (
    "Les tests s'exécutent dans un conteneur Docker jetable, sans réseau ni accès au "
    "socket Docker, avec un système de fichiers racine en lecture seule. Les dépendances "
    "externes du projet ne sont pas installées et le résultat n'est pas une garantie de "
    "sécurité du code testé."
)


def framework_payload(name: str) -> dict:
    spec = spec_for(name)
    try:
        image = spec.image
        status = worker_sandbox_status(name)
        available = status.available
        reason = status.reason
    except Exception:
        image = getattr(settings, spec.image_setting, "")
        available = False
        reason = "configuration_error"
    return {
        "name": spec.name,
        "label": spec.label,
        "language": spec.language,
        "image": image,
        "command": spec.display_command,
        "available": available,
        "reason": reason,
    }


def capabilities_payload() -> dict:
    frameworks = [framework_payload(name) for name in FRAMEWORKS]
    sandbox_ready = bool(settings.SANDBOX_ENABLED) and any(item["available"] for item in frameworks)
    return {
        "enabled": bool(settings.SANDBOX_ENABLED),
        "available": sandbox_ready,
        "frameworks": frameworks,
        "limits": {
            "timeout_seconds": settings.SANDBOX_TIMEOUT_SECONDS,
            "cpus": settings.SANDBOX_CPUS,
            "memory_mb": settings.SANDBOX_MEMORY_MB,
            "pids_limit": settings.SANDBOX_PIDS_LIMIT,
            "max_source_files": settings.SANDBOX_MAX_SOURCE_FILES,
            "max_source_bytes": settings.SANDBOX_MAX_SOURCE_BYTES,
            "log_max_chars": settings.SANDBOX_LOG_MAX_CHARS,
        },
        "isolation": {
            "network": "none",
            "root_filesystem": "read_only",
            "user": "1000:1000",
            "capabilities": "none",
            "no_new_privileges": True,
            "docker_socket": False,
            "host_environment": False,
        },
        "disclaimer": DISCLAIMER,
    }
