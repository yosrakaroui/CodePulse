from __future__ import annotations

import json
import logging

import pytest

from assistant.models import AIMessage
from assistant.tests.helpers import (
    TOKEN,
    OpenAIStub,
    build_project,
    configure_assistant,
    json_reply,
    slow_reply,
)

pytestmark = pytest.mark.django_db


def explain_url(project, finding) -> str:
    return f"/api/projects/{project.id}/assistant/findings/{finding.id}/explain/"


def test_timeout_returns_504_without_persisting(auth_client, user, monkeypatch, assistant_stub):
    configure_assistant(
        monkeypatch,
        url=assistant_stub.url,
        ASSISTANT_TIMEOUT_SECONDS=1,
    )
    assistant_stub.responder = slow_reply(2.0)
    project, finding = build_project(user)

    response = auth_client.post(explain_url(project, finding), {}, format="json")

    assert response.status_code == 504
    assert response.json()["error"]["code"] == "assistant_timeout"
    assert AIMessage.objects.count() == 0
    assert len(assistant_stub.requests) == 1


@pytest.mark.parametrize(
    "status, code, expected_status",
    [
        (500, "assistant_provider_error", 502),
        (401, "assistant_authentication_failed", 502),
        (403, "assistant_provider_forbidden", 502),
        (429, "assistant_rate_limited", 503),
        (404, "assistant_provider_error", 502),
    ],
)
def test_provider_http_errors_are_mapped(
    auth_client, user, monkeypatch, assistant_stub, status, code, expected_status
):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    assistant_stub.responder = lambda _request: json_reply({"error": "upstream"}, status=status)
    project, finding = build_project(user)

    response = auth_client.post(explain_url(project, finding), {}, format="json")

    assert response.status_code == expected_status
    assert response.json()["error"]["code"] == code
    assert TOKEN not in response.content.decode()
    assert AIMessage.objects.count() == 0


def test_unknown_model_is_reported_explicitly(auth_client, user, monkeypatch, assistant_stub):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    assistant_stub.responder = lambda _request: json_reply(
        {"error": {"code": "model_not_found", "message": "unknown model"}},
        status=404,
    )
    project, finding = build_project(user)

    response = auth_client.post(explain_url(project, finding), {}, format="json")

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "assistant_model_not_found"
    assert AIMessage.objects.count() == 0


def test_provider_sends_explicit_user_agent(auth_client, user, monkeypatch, assistant_stub):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    project, finding = build_project(user)

    response = auth_client.post(explain_url(project, finding), {}, format="json")

    assert response.status_code == 201
    assert assistant_stub.requests
    user_agent = assistant_stub.requests[0]["headers"].get("user-agent", "")
    assert user_agent.startswith("CodePulseAI/")


def test_redirect_is_refused(auth_client, user, monkeypatch, assistant_stub):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    assistant_stub.responder = lambda _request: json_reply(
        {},
        status=302,
        headers={"Location": "https://example.invalid/collect"},
    )
    project, finding = build_project(user)

    response = auth_client.post(explain_url(project, finding), {}, format="json")

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "assistant_redirect_refused"
    assert len(assistant_stub.requests) == 1


@pytest.mark.parametrize(
    "responder",
    [
        lambda _request: (200, {"Content-Type": "application/json"}, b"{not-json"),
        lambda _request: json_reply({"choices": []}),
        lambda _request: json_reply(
            {"choices": [{"message": {"role": "assistant", "content": ""}}]}
        ),
    ],
)
def test_invalid_provider_payloads_are_rejected(
    auth_client, user, monkeypatch, assistant_stub, responder
):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    assistant_stub.responder = responder
    project, finding = build_project(user)

    response = auth_client.post(explain_url(project, finding), {}, format="json")

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "assistant_invalid_response"
    assert AIMessage.objects.count() == 0


def test_oversized_provider_response_is_rejected(auth_client, user, monkeypatch, assistant_stub):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    assistant_stub.responder = lambda _request: (
        200,
        {"Content-Type": "application/json"},
        b"x" * (2 * 1024 * 1024 + 10),
    )
    project, finding = build_project(user)

    response = auth_client.post(explain_url(project, finding), {}, format="json")

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "assistant_invalid_response"
    assert AIMessage.objects.count() == 0


def test_unreachable_provider_returns_503(auth_client, user, monkeypatch):
    stub = OpenAIStub()
    configure_assistant(monkeypatch, url=stub.url, ASSISTANT_TIMEOUT_SECONDS=1)
    stub.close()
    project, finding = build_project(user)

    response = auth_client.post(explain_url(project, finding), {}, format="json")

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "assistant_unavailable"
    assert AIMessage.objects.count() == 0


def test_api_key_and_prompt_are_never_logged(auth_client, user, monkeypatch, assistant_stub):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    assistant_stub.responder = lambda _request: json_reply({"error": "unauthorized"}, status=401)
    project, finding = build_project(user)
    captured: list[str] = []

    class Capture(logging.Handler):
        def emit(self, record):
            captured.append(record.getMessage())

    logger = logging.getLogger("codepulse.assistant")
    previous_level = logger.level
    logger.setLevel(logging.WARNING)
    handler = Capture()
    logger.addHandler(handler)
    try:
        response = auth_client.post(
            explain_url(project, finding),
            {"question": "Question très secrète"},
            format="json",
        )
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)

    assert response.status_code == 502
    joined = "\n".join(captured)
    assert TOKEN not in joined
    assert "Question très secrète" not in joined
    assert "unauthorized" in joined
    assert TOKEN not in json.dumps(response.json())
