from __future__ import annotations

import pytest
from rest_framework.test import APIClient

from assistant.tests.helpers import TOKEN, build_project, configure_assistant

pytestmark = pytest.mark.django_db

STATUS_URL = "/api/assistant/status/"


def explain_url(project, finding) -> str:
    return f"/api/projects/{project.id}/assistant/findings/{finding.id}/explain/"


def test_status_defaults_to_disabled_and_never_calls_provider(
    auth_client, user, monkeypatch, assistant_stub
):
    configure_assistant(
        monkeypatch,
        url=assistant_stub.url,
        ASSISTANT_ENABLED=False,
    )
    project, finding = build_project(user)

    response = auth_client.get(STATUS_URL)

    assert response.status_code == 200
    assert response.json() == {
        "enabled": False,
        "configured": False,
        "reason": "disabled",
        "message": "L'assistant IA est désactivé (ASSISTANT_ENABLED=false).",
        "provider": "openai_compatible",
        "base_url": assistant_stub.url,
        "model": "fake-model",
        "token_configured": True,
        "timeout_seconds": 5,
    }
    assert TOKEN not in response.content.decode()

    action = auth_client.post(explain_url(project, finding), {}, format="json")

    assert action.status_code == 503
    assert action.json()["error"]["code"] == "assistant_not_configured"
    assert action.json()["error"]["details"]["reason"] == "disabled"
    assert assistant_stub.requests == []


@pytest.mark.parametrize(
    "overrides, reason",
    [
        ({"ASSISTANT_BASE_URL": ""}, "base_url_missing"),
        ({"ASSISTANT_BASE_URL": "ftp://example.com/v1"}, "base_url_invalid"),
        (
            {"ASSISTANT_BASE_URL": "http://user:pass@example.com/v1"},  # pragma: allowlist secret
            "base_url_invalid",
        ),
        ({"ASSISTANT_MODEL": ""}, "model_missing"),
        ({"ASSISTANT_PROVIDER": "openai"}, "provider_unsupported"),
    ],
)
def test_incomplete_configuration_is_reported_without_network(
    auth_client, user, monkeypatch, assistant_stub, overrides, reason
):
    configure_assistant(monkeypatch, url=assistant_stub.url, **overrides)
    project, finding = build_project(user)

    status_response = auth_client.get(STATUS_URL)
    assert status_response.status_code == 200
    assert status_response.json()["enabled"] is True
    assert status_response.json()["configured"] is False
    assert status_response.json()["reason"] == reason
    assert status_response.json()["message"]

    action = auth_client.post(explain_url(project, finding), {}, format="json")

    assert action.status_code == 503
    assert action.json()["error"]["code"] == "assistant_not_configured"
    assert action.json()["error"]["details"]["reason"] == reason
    assert assistant_stub.requests == []


def test_api_key_is_optional_for_local_openai_compatible_servers(
    auth_client, user, monkeypatch, assistant_stub
):
    configure_assistant(
        monkeypatch,
        url=assistant_stub.url,
        ASSISTANT_API_KEY="",
    )
    project, finding = build_project(user)

    status_response = auth_client.get(STATUS_URL)
    assert status_response.json()["configured"] is True
    assert status_response.json()["token_configured"] is False

    response = auth_client.post(explain_url(project, finding), {}, format="json")

    assert response.status_code == 201
    assert assistant_stub.requests[0]["authorization"] == ""


def test_status_requires_authentication(api_client):
    assert api_client.get(STATUS_URL).status_code == 401
    client = APIClient()
    assert client.get(STATUS_URL).json()["error"]["code"] == "authentication_required"
