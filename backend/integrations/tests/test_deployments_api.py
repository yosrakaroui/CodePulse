from __future__ import annotations

import pytest

from integrations.tests.helpers import TOKEN, configure_gitlab, deployment_item, json_reply
from integrations.tests.test_ci_api import other_client, set_path
from projects.tests.factories import make_project

pytestmark = pytest.mark.django_db


def environments_url(project) -> str:
    return f"/api/projects/{project.id}/gitlab/environments/"


def deployments_url(project) -> str:
    return f"/api/projects/{project.id}/gitlab/deployments/"


def deployments_responder(request):
    path = request["path"]
    if path.endswith("/environments"):
        return json_reply(
            [
                {
                    "id": 7,
                    "name": "production",
                    "state": "available",
                    "external_url": "https://evil.example.invalid",
                    "last_deployment": deployment_item(11),
                },
                {
                    "id": 8,
                    "name": "staging",
                    "state": "available",
                    "last_deployment": None,
                },
            ],
            headers={"X-Next-Page": ""},
        )
    if path.endswith("/deployments"):
        return json_reply(
            [
                deployment_item(11),
                deployment_item(
                    12,
                    environment="staging",
                    status="failed",
                    deployable={"id": 5, "name": "pipeline deploy", "type": "Pipeline"},
                ),
            ],
            headers={"X-Next-Page": ""},
        )
    return json_reply({"message": "404 Not Found"}, status=404)


def test_environments_and_deployments_are_real_and_read_only(
    auth_client, user, monkeypatch, gitlab_stub
):
    configure_gitlab(monkeypatch, url=gitlab_stub.url)
    gitlab_stub.responder = deployments_responder
    project = make_project(user)
    set_path(project)

    environments = auth_client.get(environments_url(project))

    assert environments.status_code == 200
    body = environments.json()
    assert body["configured"] is True
    assert body["read_only"] is True
    assert [environment["name"] for environment in body["results"]] == [
        "production",
        "staging",
    ]
    assert body["results"][0]["link"].endswith("/group/project/-/environments/7")
    last_deployment = body["results"][0]["last_deployment"]
    assert last_deployment["status"] == "success"
    assert last_deployment["job"]["id"] == 911
    assert last_deployment["job"]["link"].endswith("/group/project/-/jobs/911")
    assert body["results"][1]["last_deployment"] is None
    assert "evil.example.invalid" not in environments.content.decode()
    assert TOKEN not in environments.content.decode()

    deployments = auth_client.get(deployments_url(project))

    assert deployments.status_code == 200
    deployment_body = deployments.json()
    assert [deployment["id"] for deployment in deployment_body["results"]] == [11, 12]
    production = deployment_body["results"][0]
    assert production["environment"] == "production"
    assert production["commit_sha"] == "b" * 40
    assert production["link"].endswith("/group/project/-/deployments/11")
    staging = deployment_body["results"][1]
    assert staging["environment"] == "staging"
    assert staging["status"] == "failed"
    assert staging["job"] is None
    assert TOKEN not in deployments.content.decode()
    deployment_requests = [
        request for request in gitlab_stub.requests if request["path"].endswith("/deployments")
    ]
    assert deployment_requests[0]["query"]["order_by"] == "created_at"
    assert deployment_requests[0]["query"]["sort"] == "desc"
    assert all(request["method"] == "GET" for request in gitlab_stub.requests)


def test_empty_deployments_are_not_replaced_by_fake_history(
    auth_client, user, monkeypatch, gitlab_stub
):
    configure_gitlab(monkeypatch, url=gitlab_stub.url)
    gitlab_stub.responder = lambda request: json_reply([], headers={"X-Next-Page": ""})
    project = make_project(user)
    set_path(project)

    environments = auth_client.get(environments_url(project)).json()
    deployments = auth_client.get(deployments_url(project)).json()

    assert environments["results"] == []
    assert environments["truncated"] is False
    assert deployments["results"] == []
    assert deployments["truncated"] is False
    assert len(gitlab_stub.requests) == 2


def test_deployments_unreachable_gitlab_returns_503(auth_client, user, monkeypatch):
    configure_gitlab(monkeypatch, url="http://127.0.0.1:1")
    project = make_project(user)
    set_path(project)

    for url in (environments_url(project), deployments_url(project)):
        response = auth_client.get(url)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "gitlab_unavailable"


def test_deployments_are_owner_only(auth_client, user, other_user, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url)
    gitlab_stub.responder = deployments_responder
    project = make_project(user)
    set_path(project)
    stranger = other_client(other_user)

    assert stranger.get(environments_url(project)).status_code == 404
    assert stranger.get(deployments_url(project)).status_code == 404
    assert gitlab_stub.requests == []


def test_environment_pagination_is_bounded(auth_client, user, monkeypatch, gitlab_stub):
    configure_gitlab(monkeypatch, url=gitlab_stub.url, GITLAB_MAX_PAGES=1)
    page = [{"id": index, "name": f"env-{index}", "state": "available"} for index in range(1, 51)]
    gitlab_stub.responder = lambda request: json_reply(page, headers={"X-Next-Page": "2"})
    project = make_project(user)
    set_path(project)

    body = auth_client.get(environments_url(project)).json()

    assert body["truncated"] is True
    assert len(body["results"]) == 50
    assert len(gitlab_stub.requests) == 1


def test_disabled_gitlab_does_not_call_the_network_for_deployments(
    auth_client, user, monkeypatch, gitlab_stub
):
    configure_gitlab(monkeypatch, url=gitlab_stub.url, GITLAB_ENABLED=False)
    project = make_project(user)
    type(project).objects.filter(pk=project.pk).update(gitlab_project_path="group/project")

    for url in (environments_url(project), deployments_url(project)):
        response = auth_client.get(url)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "gitlab_not_configured"
    assert gitlab_stub.requests == []
