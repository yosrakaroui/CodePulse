from __future__ import annotations

import logging
import re
import time

import pytest
from rest_framework.test import APIClient

from integrations.tests.helpers import (
    TOKEN,
    configure_gitlab,
    job_item,
    json_reply,
    pipeline_item,
)
from projects.tests.factories import make_project

pytestmark = pytest.mark.django_db

STATUS_URL = "/api/integrations/gitlab/status/"


def pipelines_url(project) -> str:
    return f"/api/projects/{project.id}/gitlab/pipelines/"


def pipeline_url(project, pipeline_id: int = 101) -> str:
    return f"/api/projects/{project.id}/gitlab/pipelines/{pipeline_id}/"


def set_path(project, path: str = "group/project"):
    type(project).objects.filter(pk=project.pk).update(gitlab_project_path=path)
    project.refresh_from_db()


def other_client(other_user) -> APIClient:
    client = APIClient()
    client.force_authenticate(other_user)
    return client


def ci_responder(request):
    path = request["path"]
    if path.endswith("/jobs"):
        return json_reply(
            [
                job_item(1, name="build", stage="build", duration=5.0),
                job_item(2, name="test", stage="test", duration=12.5),
            ],
            headers={"X-Next-Page": ""},
        )
    detail = re.search(r"/pipelines/(\d+)$", path)
    if detail:
        pipeline_id = int(detail.group(1))
        if pipeline_id == 101:
            payload = pipeline_item(101) | {
                "duration": 42.5,
                "finished_at": "2026-10-20T10:00:42Z",
            }
            return json_reply(payload)
        if pipeline_id == 102:
            payload = pipeline_item(
                102,
                status="failed",
                ref="dev",
                sha="c" * 40,
                short_id="ccccccc",
            ) | {"duration": 3.2, "finished_at": "2026-10-20T10:00:03Z"}
            return json_reply(payload)
        return json_reply({"message": "404 Not Found"}, status=404)
    if path.endswith("/pipelines"):
        return json_reply(
            [
                pipeline_item(101),
                pipeline_item(102, status="failed", ref="dev", sha="c" * 40, short_id="ccccccc"),
            ],
            headers={"X-Next-Page": ""},
        )
    return json_reply({"message": "404 Not Found"}, status=404)


def test_status_defaults_to_disabled(auth_client, user, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url, GITLAB_ENABLED=False)
    project = make_project(user)
    set_path(project)

    status_response = auth_client.get(STATUS_URL)
    assert status_response.status_code == 200
    assert status_response.json() == {
        "enabled": False,
        "configured": False,
        "reason": "disabled",
        "message": "L'intégration GitLab est désactivée (GITLAB_ENABLED=false).",
        "base_url": gitlab_stub.url,
        "token_configured": True,
    }

    response = auth_client.get(pipelines_url(project))
    assert response.status_code == 503
    body = response.json()["error"]
    assert body["code"] == "gitlab_not_configured"
    assert body["details"]["reason"] == "disabled"
    assert gitlab_stub.requests == []


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"GITLAB_TOKEN": ""}, "token_missing"),
        ({"GITLAB_ALLOWED_HOSTS": ["gitlab.example.com"]}, "host_not_allowed"),
        ({"GITLAB_ALLOW_INSECURE_HTTP": False}, "insecure_http_refused"),
        ({"GITLAB_URL": "ftp://127.0.0.1/gitlab"}, "url_invalid"),
    ],
)
def test_configuration_problems_are_reported_without_network(
    auth_client, user, monkeypatch, gitlab_stub, overrides, reason
):
    configure_gitlab(monkeypatch, url=gitlab_stub.url, **overrides)
    project = make_project(user)
    set_path(project)

    status_body = auth_client.get(STATUS_URL).json()
    assert status_body["enabled"] is True
    assert status_body["configured"] is False
    assert status_body["reason"] == reason

    response = auth_client.get(pipelines_url(project))
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "gitlab_not_configured"
    assert response.json()["error"]["details"]["reason"] == reason
    assert gitlab_stub.requests == []


def test_configured_status_never_exposes_the_token(auth_client, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url)

    response = auth_client.get(STATUS_URL)

    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is True
    assert body["token_configured"] is True
    assert TOKEN not in response.content.decode()


def test_missing_and_invalid_project_path_are_explicit(auth_client, user, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url)
    project = make_project(user)

    response = auth_client.get(pipelines_url(project))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "gitlab_project_path_missing"

    set_path(project, "../secret")
    response = auth_client.get(pipelines_url(project))
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "gitlab_project_path_invalid"
    assert gitlab_stub.requests == []


def test_pipeline_list_detail_and_cache(auth_client, user, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url)
    gitlab_stub.responder = ci_responder
    project = make_project(user)
    set_path(project)

    response = auth_client.get(pipelines_url(project))

    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is True
    assert body["read_only"] is True
    assert body["project_path"] == "group/project"
    assert body["truncated"] is False
    assert [item["id"] for item in body["results"]] == [101, 102]
    assert body["results"][0]["branch"] == "main"
    assert body["results"][0]["commit_short_id"] == "aaaaaaa"
    assert body["results"][0]["duration_seconds"] == 42
    assert body["results"][1]["duration_seconds"] == 3
    assert body["results"][0]["status"] == "success"
    assert body["results"][1]["status"] == "failed"
    assert body["results"][0]["link"].endswith("/group/project/-/pipelines/101")
    assert "evil.example.invalid" not in response.content.decode()
    assert TOKEN not in response.content.decode()
    assert all(request["token"] == TOKEN for request in gitlab_stub.requests)
    assert all(request["method"] == "GET" for request in gitlab_stub.requests)
    list_requests = [
        request for request in gitlab_stub.requests if request["path"].endswith("/pipelines")
    ]
    assert list_requests[0]["path"].endswith("/projects/group%2Fproject/pipelines")
    assert list_requests[0]["query"]["order_by"] == "updated_at"
    assert list_requests[0]["query"]["sort"] == "desc"

    calls_after_first_read = len(gitlab_stub.requests)
    cached = auth_client.get(pipelines_url(project))
    assert cached.status_code == 200
    assert len(gitlab_stub.requests) == calls_after_first_read

    detail = auth_client.get(pipeline_url(project, 101))

    assert detail.status_code == 200
    detail_body = detail.json()
    assert detail_body["pipeline"]["id"] == 101
    assert detail_body["pipeline"]["duration_seconds"] == 42
    assert detail_body["stages"] == ["build", "test"]
    assert [job["name"] for job in detail_body["jobs"]] == ["build", "test"]
    assert detail_body["jobs"][0]["link"].endswith("/group/project/-/jobs/1")
    assert TOKEN not in detail.content.decode()


def test_pipeline_list_marks_truncation(auth_client, user, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url, GITLAB_PAGE_SIZE=2)
    gitlab_stub.responder = lambda request: json_reply(
        [pipeline_item(101), pipeline_item(102)],
        headers={"X-Next-Page": "2"},
    )
    project = make_project(user)
    set_path(project)

    body = auth_client.get(pipelines_url(project)).json()

    assert body["truncated"] is True
    assert len(body["results"]) == 2


def test_unknown_pipeline_returns_404(auth_client, user, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url)
    project = make_project(user)
    set_path(project)

    response = auth_client.get(pipeline_url(project, 999))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "gitlab_pipeline_not_found"


def test_gitlab_auth_failure_is_a_502_and_never_leaks_the_token(
    auth_client, user, monkeypatch, gitlab_stub
):
    configure_gitlab(monkeypatch, url=gitlab_stub.url)
    gitlab_stub.responder = lambda request: json_reply({"message": "401"}, status=401)
    project = make_project(user)
    set_path(project)

    response = auth_client.get(pipelines_url(project))

    assert response.status_code == 502
    body = response.json()["error"]
    assert body["code"] == "gitlab_authentication_failed"
    assert TOKEN not in response.content.decode()

    records: list[str] = []
    handler = logging.Handler()
    handler.emit = lambda record: records.append(record.getMessage())
    logger = logging.getLogger("codepulse.integrations")
    previous_level = logger.level
    logger.setLevel(logging.DEBUG)
    logger.addHandler(handler)
    try:
        auth_client.get(pipelines_url(project))
    finally:
        logger.removeHandler(handler)
        logger.setLevel(previous_level)

    assert any("Lecture GitLab en échec" in message for message in records)
    assert all(TOKEN not in message for message in records)


def test_gitlab_timeout_returns_503(auth_client, user, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url, GITLAB_TIMEOUT_SECONDS=1)
    project = make_project(user)
    set_path(project)

    def slow_response(request):
        time.sleep(1.2)
        return json_reply([], headers={"X-Next-Page": ""})

    gitlab_stub.responder = slow_response

    response = auth_client.get(pipelines_url(project))

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "gitlab_unavailable"
    assert response.json()["error"]["details"]["reason"] == "timeout"


def test_gitlab_unreachable_returns_503(auth_client, user, monkeypatch):
    configure_gitlab(monkeypatch, url="http://127.0.0.1:1")
    project = make_project(user)
    set_path(project)

    response = auth_client.get(pipelines_url(project))

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "gitlab_unavailable"
    assert response.json()["error"]["details"]["reason"] == "unreachable"


def test_gitlab_redirect_is_refused(auth_client, user, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url)
    gitlab_stub.responder = lambda request: (302, {"Location": "https://example.com/"}, b"")
    project = make_project(user)
    set_path(project)

    response = auth_client.get(pipelines_url(project))

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "gitlab_redirect_refused"


def test_invalid_gitlab_payload_is_a_502(auth_client, user, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url)
    gitlab_stub.responder = lambda request: json_reply({"unexpected": True})
    project = make_project(user)
    set_path(project)

    response = auth_client.get(pipelines_url(project))

    assert response.status_code == 502
    assert response.json()["error"]["code"] == "gitlab_invalid_response"


def test_project_endpoints_are_owner_only(auth_client, user, other_user, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url)
    gitlab_stub.responder = ci_responder
    project = make_project(user)
    set_path(project)
    stranger = other_client(other_user)

    assert auth_client.get(STATUS_URL).status_code == 200
    for url in (
        pipelines_url(project),
        pipeline_url(project, 101),
    ):
        assert stranger.get(url).status_code == 404
    assert gitlab_stub.requests == []


def test_gitlab_endpoints_require_authentication(api_client, user):
    project = make_project(user)

    assert api_client.get(STATUS_URL).status_code == 401
    assert api_client.get(pipelines_url(project)).status_code == 401
    assert api_client.get(pipeline_url(project)).status_code == 401


def test_gitlab_read_endpoints_are_read_only(auth_client, user, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url)
    gitlab_stub.responder = ci_responder
    project = make_project(user)
    set_path(project)

    assert auth_client.post(pipelines_url(project)).status_code == 405
    assert auth_client.post(pipeline_url(project, 101)).status_code == 405
    assert gitlab_stub.requests == []


def test_project_gitlab_path_is_writable_and_validated(auth_client, user):
    project = make_project(user)
    url = f"/api/projects/{project.id}/"

    response = auth_client.patch(
        url, {"gitlab_project_path": "  group/sub/project  "}, format="json"
    )

    assert response.status_code == 200
    assert response.json()["gitlab_project_path"] == "group/sub/project"
    project.refresh_from_db()
    assert project.gitlab_project_path == "group/sub/project"

    for invalid in (
        "https://gitlab.com/group/project",
        "group//project",
        "../secret",
        "group project",
        "/group/project",
    ):
        rejected = auth_client.patch(url, {"gitlab_project_path": invalid}, format="json")
        assert rejected.status_code == 400, invalid
        assert "gitlab_project_path" in rejected.json()["error"]["details"]

    cleared = auth_client.patch(url, {"gitlab_project_path": ""}, format="json")
    assert cleared.status_code == 200
    assert cleared.json()["gitlab_project_path"] == ""
