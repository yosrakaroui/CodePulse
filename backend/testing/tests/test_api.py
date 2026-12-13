import json

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from projects.tests.factories import (
    make_empty_project,
    make_project,
    make_source,
    set_import_status,
)
from testing.models import TestRun
from testing.tests.helpers import FailingTask, NoopTask, allow_sandbox

pytestmark = pytest.mark.django_db


def project_with_pytest(user):
    return make_project(
        user,
        [make_source("tests/test_app.py", "def test_ok():\n    assert True\n")],
    )


def project_with_jest(user):
    return make_project(
        user,
        [
            make_source("package.json", json.dumps({"devDependencies": {"jest": "^29.0.0"}})),
            make_source("math.test.js", "test('ok', () => { expect(1).toBe(1); });\n"),
        ],
    )


def url(project):
    return f"/api/projects/{project.id}/test-runs/"


def post(client, project, payload=None):
    return client.post(url(project), payload or {}, format="json")


def other_client(other_user):
    client = APIClient()
    client.force_authenticate(other_user)
    return client


def test_testing_endpoints_require_authentication(api_client, user):
    project = project_with_pytest(user)

    assert api_client.get(url(project)).status_code == 401
    assert api_client.post(url(project)).status_code == 401
    assert api_client.get("/api/testing/capabilities/").status_code == 401
    assert api_client.get(f"/api/test-runs/{project.id}/").status_code == 401


def test_create_run_accepts_pytest_and_returns_202(auth_client, user, monkeypatch):
    allow_sandbox(monkeypatch)
    monkeypatch.setattr("testing.api.views.run_project_tests", NoopTask())
    project = project_with_pytest(user)

    response = post(auth_client, project)

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == TestRun.Status.PENDING
    assert body["framework"] == "pytest"
    assert body["project_id"] == str(project.id)
    assert body["command"].startswith("python -m pytest")
    assert body["output"] == ""

    run = TestRun.objects.get(project=project)
    assert run.requested_by == user
    listing = auth_client.get(url(project))
    assert listing.status_code == 200
    assert listing.json()["count"] == 1
    detail = auth_client.get(f"/api/test-runs/{run.id}/")
    assert detail.status_code == 200
    assert detail.json()["id"] == str(run.id)


def test_create_run_autodetects_framework(auth_client, user, monkeypatch):
    allow_sandbox(monkeypatch)
    monkeypatch.setattr("testing.api.views.run_project_tests", NoopTask())
    project = project_with_jest(user)

    response = post(auth_client, project)

    assert response.status_code == 202
    assert response.json()["framework"] == "jest"


def test_unknown_command_field_is_rejected(auth_client, user, monkeypatch):
    allow_sandbox(monkeypatch)
    monkeypatch.setattr("testing.api.views.run_project_tests", NoopTask())
    project = project_with_pytest(user)

    response = post(
        auth_client,
        project,
        {"framework": "pytest", "command": "rm -rf /"},
    )

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"
    assert TestRun.objects.count() == 0


def test_missing_framework_returns_409(auth_client, user):
    project = make_project(user, [make_source("app.py", "print('ok')\n")])

    response = post(auth_client, project)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "test_framework_unavailable"


def test_disabled_sandbox_returns_503(auth_client, user, monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", False)
    project = project_with_pytest(user)

    response = post(auth_client, project)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "sandbox_disabled"


def test_missing_image_returns_503(auth_client, user, monkeypatch):
    allow_sandbox(monkeypatch, available=False, reason="image_missing")
    project = project_with_pytest(user)

    response = post(auth_client, project)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "sandbox_unavailable"


def test_empty_and_unfinished_projects_are_rejected(auth_client, user, monkeypatch):
    allow_sandbox(monkeypatch)
    empty = make_empty_project(user)
    unfinished = project_with_pytest(user)
    set_import_status(unfinished, "pending")

    empty_response = post(auth_client, empty)
    unfinished_response = post(auth_client, unfinished)

    assert empty_response.status_code == 409
    assert empty_response.json()["error"]["code"] == "project_empty"
    assert unfinished_response.status_code == 409
    assert unfinished_response.json()["error"]["code"] == "project_not_ready"


def test_second_run_is_rejected_while_active(auth_client, user, monkeypatch):
    allow_sandbox(monkeypatch)
    monkeypatch.setattr("testing.api.views.run_project_tests", NoopTask())
    project = project_with_pytest(user)
    first = post(auth_client, project).json()

    response = post(auth_client, project)

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "test_run_in_progress"
    assert error["details"]["test_run_id"] == first["id"]


def test_queue_failure_returns_503_and_marks_run_failed(auth_client, user, monkeypatch):
    allow_sandbox(monkeypatch)
    monkeypatch.setattr("testing.api.views.run_project_tests", FailingTask())
    project = project_with_pytest(user)

    response = post(auth_client, project)

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "test_service_unavailable"
    run = TestRun.objects.get(project=project)
    assert run.status == TestRun.Status.FAILED
    assert run.error_code == "test_service_unavailable"


def test_invalid_status_filter_is_rejected(auth_client, user):
    project = project_with_pytest(user)

    response = auth_client.get(url(project), {"status": "unknown"})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_other_user_cannot_read_run_or_trigger_tests(auth_client, other_user, user, monkeypatch):
    allow_sandbox(monkeypatch)
    monkeypatch.setattr("testing.api.views.run_project_tests", NoopTask())
    project = project_with_pytest(user)
    run_id = post(auth_client, project).json()["id"]

    assert other_client(other_user).get(f"/api/test-runs/{run_id}/").status_code == 404
    assert post(other_client(other_user), project).status_code == 404


def test_capabilities_report_isolation(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", True)
    monkeypatch.setattr(
        "testing.services.capabilities.worker_sandbox_status",
        lambda framework: type(
            "Status",
            (),
            {"available": True, "reason": "sandbox_ready"},
        )(),
    )

    response = auth_client.get("/api/testing/capabilities/")

    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is True
    assert body["available"] is True
    assert {item["name"] for item in body["frameworks"]} == {"pytest", "jest", "vitest"}
    assert body["isolation"]["network"] == "none"
    assert body["isolation"]["docker_socket"] is False
    assert body["limits"]["max_source_files"] > 0
    assert body["disclaimer"]


def test_capabilities_when_disabled(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", False)

    response = auth_client.get("/api/testing/capabilities/")

    assert response.status_code == 200
    body = response.json()
    assert body["enabled"] is False
    assert body["available"] is False
    assert all(item["reason"] == "sandbox_disabled" for item in body["frameworks"])
