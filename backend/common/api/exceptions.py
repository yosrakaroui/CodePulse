from __future__ import annotations

import logging
from typing import Any

from django.http import Http404, JsonResponse
from rest_framework import status
from rest_framework.exceptions import (
    AuthenticationFailed,
    MethodNotAllowed,
    NotAuthenticated,
    NotFound,
    ParseError,
    PermissionDenied,
    Throttled,
    UnsupportedMediaType,
    ValidationError,
)
from rest_framework.response import Response
from rest_framework.views import exception_handler

logger = logging.getLogger("codepulse.errors")


def error_body(
    code: str,
    message: str,
    details: Any = None,
    request_id: str = "-",
) -> dict[str, Any]:
    return {
        "error": {
            "code": code,
            "message": message,
            "details": details,
            "request_id": request_id,
        }
    }


def api_exception_handler(exc: Exception, context: dict[str, Any]) -> Response | None:
    response = exception_handler(exc, context)
    if response is None:
        return None

    request = context.get("request")
    request_id = getattr(request, "request_id", "-")
    details: Any = None

    if isinstance(exc, ValidationError):
        code = "validation_error"
        message = "Les données fournies sont invalides."
        details = response.data
    elif isinstance(exc, NotAuthenticated):
        code = "authentication_required"
        message = "Authentification requise."
    elif isinstance(exc, AuthenticationFailed):
        code = "authentication_failed"
        message = "Authentification refusée."
    elif isinstance(exc, PermissionDenied):
        code = "permission_denied"
        message = "Vous n'avez pas accès à cette ressource."
    elif isinstance(exc, (NotFound, Http404)):
        code = "not_found"
        message = "Ressource introuvable."
    elif isinstance(exc, MethodNotAllowed):
        code = "method_not_allowed"
        message = "Méthode HTTP non autorisée."
    elif isinstance(exc, UnsupportedMediaType):
        code = "unsupported_media_type"
        message = "Type de contenu non pris en charge."
    elif isinstance(exc, ParseError):
        code = "invalid_payload"
        message = "Corps de requête illisible."
    elif isinstance(exc, Throttled):
        code = "throttled"
        message = "Trop de requêtes. Réessayez plus tard."
        details = {"retry_after_seconds": exc.wait}
    else:
        code = "api_error"
        message = "La requête a échoué."

    response.data = error_body(code, message, details, request_id)
    return response


def api_404(request, exception=None) -> JsonResponse:
    return JsonResponse(
        error_body(
            "not_found",
            "Ressource introuvable.",
            request_id=getattr(request, "request_id", "-"),
        ),
        status=status.HTTP_404_NOT_FOUND,
    )


def api_403(request) -> JsonResponse:
    return JsonResponse(
        error_body(
            "permission_denied",
            "Vous n'avez pas accès à cette ressource.",
            request_id=getattr(request, "request_id", "-"),
        ),
        status=status.HTTP_403_FORBIDDEN,
    )


def api_500(request) -> JsonResponse:
    logger.error("Erreur serveur non gérée sur %s", request.path)
    return JsonResponse(
        error_body(
            "internal_error",
            "Une erreur interne est survenue.",
            request_id=getattr(request, "request_id", "-"),
        ),
        status=status.HTTP_500_INTERNAL_SERVER_ERROR,
    )
