"""Formatteur de logs JSON avec masquage des secrets connus et détectés."""

from __future__ import annotations

import json
import logging
from datetime import UTC, datetime
from functools import lru_cache

from common.context import request_id_var
from common.masking import mask_known_values, mask_secrets

_MAX_MESSAGE = 8000
_MAX_EXCEPTION = 12000


@lru_cache(maxsize=1)
def _known_secret_values() -> tuple[str, ...]:
    try:
        from django.conf import settings

        values = [
            getattr(settings, "SECRET_KEY", ""),
            settings.DATABASES.get("default", {}).get("PASSWORD", ""),
            getattr(settings, "ASSISTANT_API_KEY", ""),
            getattr(settings, "GITLAB_TOKEN", ""),
            getattr(settings, "GITHUB_TOKEN", ""),
            getattr(settings, "SONARQUBE_TOKEN", ""),
        ]
        broker = getattr(settings, "CELERY_BROKER_URL", "")
        if broker.startswith("redis://"):
            remainder = broker[len("redis://") :].split("/")[0]
            if "@" in remainder:
                values.append(remainder.rsplit("@", 1)[0].split(":", 1)[-1])
        return tuple(str(v) for v in values if v and len(str(v)) >= 6)
    except Exception:
        return ()


def _sanitize(text: str, limit: int) -> str:
    sanitized = mask_known_values(mask_secrets(text), _known_secret_values())
    if len(sanitized) > limit:
        sanitized = sanitized[:limit] + "... [tronque]"
    return sanitized


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "timestamp": datetime.now(UTC)
            .isoformat(timespec="milliseconds")
            .replace("+00:00", "Z"),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_var.get(),
            "message": _sanitize(record.getMessage(), _MAX_MESSAGE),
        }
        if record.exc_info:
            payload["exception"] = _sanitize(self.formatException(record.exc_info), _MAX_EXCEPTION)
        return json.dumps(payload, ensure_ascii=False, default=str)
