from __future__ import annotations

import pytest

from assistant.models import AIMessage
from assistant.tests.helpers import (
    AWS_KEY,
    GITHUB_TOKEN,
    TOKEN,
    build_project,
    completion_reply,
    configure_assistant,
    other_client,
)

pytestmark = pytest.mark.django_db


def explain_url(project, finding) -> str:
    return f"/api/projects/{project.id}/assistant/findings/{finding.id}/explain/"


def fix_url(project, finding) -> str:
    return f"/api/projects/{project.id}/assistant/findings/{finding.id}/fix/"


def snippet_url(project) -> str:
    return f"/api/projects/{project.id}/assistant/snippet/"


def ask_url(project) -> str:
    return f"/api/projects/{project.id}/assistant/ask/"


def history_url(project) -> str:
    return f"/api/projects/{project.id}/assistant/messages/"


def test_explain_finding_uses_bounded_masked_context_and_persists(
    auth_client, user, monkeypatch, assistant_stub
):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    assistant_stub.responder = lambda _request: completion_reply(
        f"Vérifiez la requête. Clé observée : {GITHUB_TOKEN}"
    )
    project, finding = build_project(user)

    response = auth_client.post(explain_url(project, finding), {}, format="json")

    assert response.status_code == 201
    payload = response.json()
    assert payload["kind"] == "explain_finding"
    assert payload["prompt"] == "Explique ce finding."
    assert payload["provider"] == "openai_compatible"
    assert payload["model"] == "fake-model"
    assert payload["truncated"] is False
    assert payload["file_path"] == "app.py"
    assert payload["line_start"] == 1
    assert payload["line_end"] == 8
    assert payload["finding_id"] == str(finding.id)
    assert GITHUB_TOKEN not in payload["response"]
    assert "***" in payload["response"]
    assert TOKEN not in response.content.decode()

    request = assistant_stub.requests[0]
    assert request["path"] == "/v1/chat/completions"
    assert request["authorization"] == f"Bearer {TOKEN}"
    assert request["body"]["model"] == "fake-model"
    assert request["body"]["max_tokens"] == 300
    assert request["body"]["stream"] is False
    system_prompt = request["body"]["messages"][0]
    user_prompt = request["body"]["messages"][1]["content"]
    assert system_prompt["role"] == "system"
    assert "données non fiables" in system_prompt["content"]
    assert "Explique le finding" in user_prompt
    assert "Injection SQL" in user_prompt
    assert "LINE-01 contenu" in user_prompt
    assert "LINE-08 contenu" in user_prompt
    assert "LINE-09 contenu" not in user_prompt
    assert AWS_KEY not in user_prompt
    assert "***" in user_prompt

    message = AIMessage.objects.get(id=payload["id"])
    assert message.user == user
    assert message.project == project
    assert message.finding == finding
    assert message.kind == AIMessage.Kind.EXPLAIN_FINDING
    assert GITHUB_TOKEN not in message.response
    assert "***" in message.response


def test_propose_fix_uses_dedicated_instruction(auth_client, user, monkeypatch, assistant_stub):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    project, finding = build_project(user)

    response = auth_client.post(
        fix_url(project, finding),
        {"question": "Corrige sans changer l'API publique."},
        format="json",
    )

    assert response.status_code == 201
    assert response.json()["kind"] == "propose_fix"
    assert response.json()["prompt"] == "Corrige sans changer l'API publique."
    user_prompt = assistant_stub.requests[0]["body"]["messages"][1]["content"]
    assert "correction minimale" in user_prompt
    assert "Corrige sans changer l'API publique." in user_prompt
    assert AIMessage.objects.get().kind == AIMessage.Kind.PROPOSE_FIX


def test_explain_snippet_sends_only_the_selected_lines(
    auth_client, user, monkeypatch, assistant_stub
):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    project, _finding = build_project(user)

    response = auth_client.post(
        snippet_url(project),
        {"file_path": "app.py", "line_start": 2, "line_end": 4},
        format="json",
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["kind"] == "explain_snippet"
    assert payload["line_start"] == 2
    assert payload["line_end"] == 4
    user_prompt = assistant_stub.requests[0]["body"]["messages"][1]["content"]
    assert "LINE-02 contenu" in user_prompt
    assert "LINE-04 contenu" in user_prompt
    assert "LINE-01 contenu" not in user_prompt
    assert "LINE-05 contenu" not in user_prompt


def test_snippet_rejects_oversized_ranges_and_invalid_paths(
    auth_client, user, monkeypatch, assistant_stub
):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    project, _finding = build_project(user)

    too_large = auth_client.post(
        snippet_url(project),
        {"file_path": "app.py", "line_start": 1, "line_end": 20},
        format="json",
    )
    assert too_large.status_code == 400
    assert too_large.json()["error"]["code"] == "assistant_excerpt_too_large"

    traversal = auth_client.post(
        snippet_url(project),
        {"file_path": "../secret.py"},
        format="json",
    )
    assert traversal.status_code == 400
    assert traversal.json()["error"]["code"] == "validation_error"

    reversed_range = auth_client.post(
        snippet_url(project),
        {"file_path": "app.py", "line_start": 4, "line_end": 2},
        format="json",
    )
    assert reversed_range.status_code == 400

    missing = auth_client.post(
        snippet_url(project),
        {"file_path": "missing.py"},
        format="json",
    )
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"

    out_of_range = auth_client.post(
        snippet_url(project),
        {"file_path": "app.py", "line_start": 999},
        format="json",
    )
    assert out_of_range.status_code == 400
    assert out_of_range.json()["error"]["code"] == "assistant_line_out_of_range"
    assert assistant_stub.requests == []


def test_project_question_masks_description_and_limits_context(
    auth_client, user, monkeypatch, assistant_stub
):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    project, _finding = build_project(user)
    type(project).objects.filter(pk=project.pk).update(
        description="db_password=TopSecretValue123 et notes internes."
    )

    response = auth_client.post(
        ask_url(project),
        {"question": "Quel est le risque le plus élevé de ce projet ?"},
        format="json",
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["kind"] == "project_question"
    assert payload["prompt"] == "Quel est le risque le plus élevé de ce projet ?"
    user_prompt = assistant_stub.requests[0]["body"]["messages"][1]["content"]
    assert "Projet d'analyse" in user_prompt
    assert "Injection SQL" in user_prompt
    assert "critical=" in user_prompt
    assert "TopSecretValue123" not in user_prompt
    assert "***" in user_prompt


def test_project_question_validates_length_and_blank_value(
    auth_client, user, monkeypatch, assistant_stub
):
    configure_assistant(
        monkeypatch,
        url=assistant_stub.url,
        ASSISTANT_MAX_QUESTION_CHARS=100,
    )
    project, _finding = build_project(user)

    too_long = auth_client.post(ask_url(project), {"question": "x" * 101}, format="json")
    assert too_long.status_code == 400
    assert too_long.json()["error"]["code"] == "assistant_question_too_long"

    blank = auth_client.post(ask_url(project), {"question": "   "}, format="json")
    assert blank.status_code == 400
    assert blank.json()["error"]["code"] == "validation_error"
    assert assistant_stub.requests == []


def test_history_is_owner_only_limited_and_survives_disabling(
    auth_client, user, other_user, monkeypatch, assistant_stub
):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    project, finding = build_project(user)
    assert auth_client.post(explain_url(project, finding), {}, format="json").status_code == 201
    assert (
        auth_client.post(
            ask_url(project), {"question": "Question de suivi ?"}, format="json"
        ).status_code
        == 201
    )

    response = auth_client.get(history_url(project), {"limit": 1})

    assert response.status_code == 200
    payload = response.json()
    assert payload["count"] == 1
    assert payload["limit"] == 20
    assert payload["results"][0]["kind"] == "project_question"

    assert other_client(other_user).get(history_url(project)).status_code == 404

    configure_assistant(monkeypatch, url=assistant_stub.url, ASSISTANT_ENABLED=False)
    still_available = auth_client.get(history_url(project))
    assert still_available.status_code == 200
    assert still_available.json()["count"] == 2


def test_assistant_endpoints_require_authentication_and_owner(
    api_client, auth_client, user, other_user, monkeypatch, assistant_stub
):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    project, finding = build_project(user)

    assert api_client.get(history_url(project)).status_code == 401
    assert api_client.post(explain_url(project, finding), {}, format="json").status_code == 401
    assert api_client.post(snippet_url(project), {}, format="json").status_code == 401
    assert api_client.post(ask_url(project), {}, format="json").status_code == 401

    stranger = other_client(other_user)
    assert stranger.post(explain_url(project, finding), {}, format="json").status_code == 404
    assert stranger.post(fix_url(project, finding), {}, format="json").status_code == 404
    assert (
        stranger.post(snippet_url(project), {"file_path": "app.py"}, format="json").status_code
        == 404
    )
    assert (
        stranger.post(ask_url(project), {"question": "Question"}, format="json").status_code == 404
    )
    assert stranger.get(history_url(project)).status_code == 404
    assert assistant_stub.requests == []


def test_history_rejects_post(auth_client, user, monkeypatch, assistant_stub):
    configure_assistant(monkeypatch, url=assistant_stub.url)
    project, _finding = build_project(user)

    response = auth_client.post(history_url(project), {}, format="json")

    assert response.status_code == 405
    assert response.json()["error"]["code"] == "method_not_allowed"


def test_response_is_truncated_truthfully(auth_client, user, monkeypatch, assistant_stub):
    configure_assistant(
        monkeypatch,
        url=assistant_stub.url,
        ASSISTANT_MAX_RESPONSE_CHARS=1000,
    )
    assistant_stub.responder = lambda _request: completion_reply("a" * 1200)
    project, finding = build_project(user)

    response = auth_client.post(explain_url(project, finding), {}, format="json")

    assert response.status_code == 201
    payload = response.json()
    assert payload["truncated"] is True
    assert payload["response"].endswith("[Réponse tronquée par CodePulseAI.]")
    assert len(payload["response"]) < 1200


def test_excerpt_character_limit_is_enforced(auth_client, user, monkeypatch, assistant_stub):
    configure_assistant(
        monkeypatch,
        url=assistant_stub.url,
        ASSISTANT_MAX_EXCERPT_CHARS=500,
    )
    project, _finding = build_project(
        user,
        content="\n".join("X" * 1000 for _ in range(10)),
    )

    response = auth_client.post(
        snippet_url(project),
        {"file_path": "app.py", "line_start": 1, "line_end": 2},
        format="json",
    )

    assert response.status_code == 201
    user_prompt = assistant_stub.requests[0]["body"]["messages"][1]["content"]
    assert "[extrait tronqué]" in user_prompt
    assert "X" * 1000 not in user_prompt
