from __future__ import annotations

import logging
import re
import time
import uuid

from django.core.exceptions import PermissionDenied
from django.http import Http404, JsonResponse

from common.api.exceptions import api_403, api_404, error_body
from common.context import request_id_var

logger = logging.getLogger("codepulse.request")
_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


class RequestIDMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        candidate = request.headers.get("X-Request-ID", "")
        request_id = candidate if _REQUEST_ID_RE.fullmatch(candidate) else uuid.uuid4().hex
        request.request_id = request_id
        token = request_id_var.set(request_id)
        started = time.monotonic()
        try:
            response = self.get_response(request)
            response["X-Request-ID"] = request_id
            duration_ms = (time.monotonic() - started) * 1000
            logger.info(
                "%s %s -> %s (%.1f ms)",
                request.method,
                request.path,
                response.status_code,
                duration_ms,
            )
            return response
        finally:
            request_id_var.reset(token)


class ErrorEnvelopeMiddleware:
    """Filet de sécurité : aucune exception non gérée ne doit produire une page HTML."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        try:
            return self.get_response(request)
        except Http404:
            return api_404(request, None)
        except PermissionDenied:
            return api_403(request)
        except Exception:
            logger.exception("Exception non gérée sur %s %s", request.method, request.path)
            response = JsonResponse(
                error_body(
                    "internal_error",
                    "Une erreur interne est survenue.",
                    request_id=getattr(request, "request_id", "-"),
                ),
                status=500,
            )
            response["X-Request-ID"] = getattr(request, "request_id", "-")
            return response
