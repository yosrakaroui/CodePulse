import pytest

from integrations.services import github_actions
from projects.tests.factories import make_project

pytestmark = pytest.mark.django_db


def test_status_is_read_only_and_does_not_expose_token(auth_client, settings):
    settings.GITHUB_ACTIONS_ENABLED = True
    settings.GITHUB_TOKEN = "ghp_private_test_token"

    response = auth_client.get("/api/integrations/github-actions/status/")

    assert response.status_code == 200
    assert response.json() == {
        "enabled": True,
        "configured": True,
        "reason": "",
        "message": "",
        "token_configured": True,
        "read_only": True,
    }
    assert "ghp_private_test_token" not in response.content.decode()


def test_workflow_list_reads_only_github_repository(auth_client, user, monkeypatch):
    project = make_project(user)
    project.source_url = "https://github.com/example/repo.git"
    project.save(update_fields=["source_url"])
    requested = []

    def fake_request(path):
        requested.append(path)
        return {
            "workflow_runs": [
                {
                    "id": 123,
                    "name": "CI",
                    "status": "completed",
                    "conclusion": "success",
                    "head_branch": "main",
                    "head_sha": "a" * 40,
                    "run_number": 8,
                    "html_url": "https://github.com/example/repo/actions/runs/123",
                }
            ]
        }

    monkeypatch.setattr(github_actions, "_request", fake_request)

    response = auth_client.get(f"/api/projects/{project.id}/github-actions/workflows/")

    assert response.status_code == 200
    assert response.json()["repository"] == "example/repo"
    assert response.json()["results"][0]["conclusion"] == "success"
    assert response.json()["read_only"] is True
    assert requested == ["/repos/example/repo/actions/runs?per_page=20"]


def test_deployments_are_listed_with_latest_status_and_trusted_link(auth_client, user, monkeypatch):
    project = make_project(user)
    project.source_url = "https://github.com/example/repo"
    project.save(update_fields=["source_url"])
    requested = []

    def fake_request(path):
        requested.append(path)
        if path.endswith("/deployments?per_page=5"):
            return [
                {
                    "id": 456,
                    "environment": "staging/review",
                    "ref": "feature-y",
                    "sha": "b" * 40,
                    "created_at": "2026-12-01T12:00:00Z",
                }
            ]
        return [
            {
                "state": "success",
                "description": "Deployment finished",
                "updated_at": "2026-12-01T12:01:00Z",
            }
        ]

    monkeypatch.setattr(github_actions, "_request", fake_request)

    response = auth_client.get(f"/api/projects/{project.id}/github-actions/deployments/")

    assert response.status_code == 200
    deployment = response.json()["results"][0]
    assert deployment["status"] == "success"
    assert deployment["environment"] == "staging/review"
    assert deployment["link"] == "https://github.com/example/repo/deployments/staging%2Freview"
    assert requested == [
        "/repos/example/repo/deployments?per_page=5",
        "/repos/example/repo/deployments/456/statuses?per_page=1",
    ]


@pytest.mark.parametrize(
    "source_url",
    [
        "https://github.com.evil.example/owner/repo",
        "https://github.com/owner/repo/../../other",
        "https://user:password@github.com/owner/repo",
        "http://github.com/owner/repo",
        "https://github.com/owner/repo?token=secret",
    ],
)
def test_invalid_repository_url_never_calls_github(auth_client, user, monkeypatch, source_url):
    project = make_project(user)
    project.source_url = source_url
    project.save(update_fields=["source_url"])
    monkeypatch.setattr(
        github_actions,
        "_request",
        lambda _path: pytest.fail("Aucun appel réseau n'est permis pour une URL invalide."),
    )

    response = auth_client.get(f"/api/projects/{project.id}/github-actions/workflows/")

    assert response.status_code == 400


def test_other_users_cannot_read_github_workflows(auth_client, other_user):
    project = make_project(other_user)

    response = auth_client.get(f"/api/projects/{project.id}/github-actions/workflows/")

    assert response.status_code == 404
