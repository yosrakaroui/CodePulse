import json
from unittest.mock import patch

import pytest
from django.core.exceptions import PermissionDenied as DjangoPermissionDenied
from django.http import Http404
from rest_framework.exceptions import NotAuthenticated, PermissionDenied, ValidationError
from rest_framework.test import APIRequestFactory

from common.api.exceptions import api_exception_handler
from common.middleware import ErrorEnvelopeMiddleware, RequestIDMiddleware


def _request():
    request = APIRequestFactory().get("/api/whatever/")
    request.request_id = "req-test-123"
    return request


@pytest.mark.parametrize(
    ("exc", "expected_status", "expected_code"),
    [
        (ValidationError({"email": ["Adresse invalide."]}), 400, "validation_error"),
        (PermissionDenied(), 403, "permission_denied"),
        (NotAuthenticated(), 401, "authentication_required"),
    ],
)
def test_drf_errors_use_uniform_envelope(exc, expected_status, expected_code):
    response = api_exception_handler(exc, {"request": _request(), "view": object()})

    assert response is not None
    assert response.status_code == expected_status
    error = response.data["error"]
    assert error["code"] == expected_code
    assert error["message"]
    assert "request_id" in error
    assert set(error) == {"code", "message", "details", "request_id"}


def test_validation_details_are_preserved():
    response = api_exception_handler(
        ValidationError({"email": ["Ce champ est obligatoire."]}),
        {"request": _request(), "view": object()},
    )

    assert response.data["error"]["details"] == {"email": ["Ce champ est obligatoire."]}


def test_drf_http404_uses_not_found_code():
    response = api_exception_handler(
        Http404(),
        {"request": _request(), "view": object()},
    )

    assert response is not None
    assert response.status_code == 404
    assert response.data["error"]["code"] == "not_found"


def test_unknown_api_route_returns_json_404(client):
    response = client.get("/api/route-inexistante/")

    assert response.status_code == 404
    assert response["Content-Type"].startswith("application/json")
    body = response.json()
    assert body["error"]["code"] == "not_found"
    assert "request_id" in body["error"]


def test_unhandled_exception_is_wrapped_without_details():
    def explode(request):
        raise RuntimeError("password=super-secret-value")

    request = _request()
    middleware = ErrorEnvelopeMiddleware(explode)

    with patch("common.middleware.logger") as logger:
        response = middleware(request)

    body = json.loads(response.content)
    assert response.status_code == 500
    assert body["error"]["code"] == "internal_error"
    assert body["error"]["request_id"] == "req-test-123"
    assert "super-secret-value" not in response.content.decode()
    assert "RuntimeError" not in response.content.decode()
    logger.exception.assert_called_once()


def test_http404_exception_is_not_transformed_to_500():
    def missing(request):
        raise Http404

    response = ErrorEnvelopeMiddleware(missing)(_request())

    assert response.status_code == 404
    assert json.loads(response.content)["error"]["code"] == "not_found"


def test_django_permission_denied_is_403():
    def denied(request):
        raise DjangoPermissionDenied

    response = ErrorEnvelopeMiddleware(denied)(_request())

    assert response.status_code == 403
    assert json.loads(response.content)["error"]["code"] == "permission_denied"


def test_request_id_is_echoed_when_valid():
    from django.http import HttpResponse

    middleware = RequestIDMiddleware(lambda request: HttpResponse("ok"))
    request = APIRequestFactory().get("/api/health/live/", HTTP_X_REQUEST_ID="abc-123")

    response = middleware(request)

    assert response["X-Request-ID"] == "abc-123"


def test_request_id_is_replaced_when_invalid():
    from django.http import HttpResponse

    middleware = RequestIDMiddleware(lambda request: HttpResponse("ok"))
    request = APIRequestFactory().get("/api/health/live/", HTTP_X_REQUEST_ID="bad id/../evil")

    response = middleware(request)

    assert response["X-Request-ID"] != "bad id/../evil"
    assert len(response["X-Request-ID"]) == 32
