from datetime import timedelta

import pytest
from django.conf import settings
from django.utils import timezone
from rest_framework.test import APIClient

from analysis.models import AnalysisRun
from analysis.tasks import run_project_analysis
from analysis.tests.factories import make_run
from projects.tests.factories import (
    make_empty_project,
    make_project,
    make_source,
    set_import_status,
)

pytestmark = pytest.mark.django_db

AWS_EXAMPLE_KEY = "AKIAIOSFODNN7EXAMPLE"


class NoopTask:
    @staticmethod
    def delay(run_id):
        return None


class FailingTask:
    @staticmethod
    def delay(run_id):
        raise RuntimeError("broker unavailable with secret")


def other_client(other_user) -> APIClient:
    client = APIClient()
    client.force_authenticate(other_user)
    return client


def trigger(client, project, payload=None):
    return client.post(f"/api/projects/{project.id}/analyses/", payload or {}, format="json")


def test_analysis_endpoints_require_authentication(api_client, user):
    project = make_project(user)

    assert api_client.get(f"/api/projects/{project.id}/analyses/").status_code == 401
    assert api_client.post(f"/api/projects/{project.id}/analyses/").status_code == 401
    assert api_client.get("/api/analysis/capabilities/").status_code == 401


def test_create_run_accepts_request_and_lists_it(auth_client, user, monkeypatch):
    monkeypatch.setattr("analysis.api.views.run_project_analysis", NoopTask())
    project = make_project(user)

    response = trigger(auth_client, project)

    assert response.status_code == 202
    body = response.json()
    assert body["status"] == AnalysisRun.Status.PENDING
    assert body["project_id"] == str(project.id)
    run = AnalysisRun.objects.get(project=project)
    assert analysis_url(project) == f"/api/projects/{project.id}/analyses/"

    listing = auth_client.get(f"/api/projects/{project.id}/analyses/")
    assert listing.status_code == 200
    assert listing.json()["count"] == 1
    assert listing.json()["results"][0]["id"] == str(run.id)


def analysis_url(project):
    return f"/api/projects/{project.id}/analyses/"


def test_create_run_stores_selected_analyzers(auth_client, user, monkeypatch):
    monkeypatch.setattr("analysis.api.views.run_project_analysis", NoopTask())
    project = make_project(user)

    response = trigger(auth_client, project, {"analyzers": ["detect_secrets", "python_ast"]})

    assert response.status_code == 202
    assert response.json()["requested_analyzers"] == ["detect_secrets", "python_ast"]
    run = AnalysisRun.objects.get(project=project)
    assert run.requested_analyzers == ["detect_secrets", "python_ast"]


def test_create_run_deduplicates_selected_analyzers(auth_client, user, monkeypatch):
    monkeypatch.setattr("analysis.api.views.run_project_analysis", NoopTask())
    project = make_project(user)

    response = trigger(auth_client, project, {"analyzers": ["python_ast", "python_ast"]})

    assert response.status_code == 202
    assert response.json()["requested_analyzers"] == ["python_ast"]


def test_unknown_analyzer_is_rejected(auth_client, user, monkeypatch):
    monkeypatch.setattr("analysis.api.views.run_project_analysis", NoopTask())
    project = make_project(user)

    response = trigger(auth_client, project, {"analyzers": ["python_ast", "inconnu"]})

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert "inconnu" in str(error["details"])
    assert not AnalysisRun.objects.filter(project=project).exists()


def test_empty_analyzer_selection_is_rejected(auth_client, user, monkeypatch):
    monkeypatch.setattr("analysis.api.views.run_project_analysis", NoopTask())
    project = make_project(user)

    response = trigger(auth_client, project, {"analyzers": []})

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"
    assert not AnalysisRun.objects.filter(project=project).exists()


def test_unavailable_analyzer_is_rejected(auth_client, user, monkeypatch):
    monkeypatch.setattr("analysis.api.views.run_project_analysis", NoopTask())
    project = make_project(user)

    response = trigger(auth_client, project, {"analyzers": ["semgrep"]})

    assert response.status_code == 400
    assert "semgrep" in str(response.json()["error"]["details"])
    assert not AnalysisRun.objects.filter(project=project).exists()


def test_selected_internal_analyzers_are_the_only_ones_executed(auth_client, user, monkeypatch):
    monkeypatch.setattr("analysis.api.views.run_project_analysis", NoopTask())
    source = 'eval("1 + 1")\npassword = "mot-de-passe-tres-long"\n'  # pragma: allowlist secret
    project = make_project(user, [make_source("app.py", source)])
    run_id = trigger(auth_client, project, {"analyzers": ["detect_secrets"]}).json()["id"]

    assert run_project_analysis.run(run_id) == "completed"

    run = AnalysisRun.objects.get(id=run_id)
    assert set(run.analyzer_status) == {"detect_secrets"}
    assert run.analyzer_status["detect_secrets"]["status"] == "completed"


def test_completed_run_is_available_through_detail(auth_client, user, monkeypatch):
    monkeypatch.setattr("analysis.api.views.run_project_analysis", NoopTask())
    project = make_project(
        user,
        [
            make_source(
                "app.py",
                'eval("1 + 1")\n' f'AWS_ACCESS_KEY_ID = "{AWS_EXAMPLE_KEY}"\n',
            )
        ],
    )
    run_id = trigger(auth_client, project).json()["id"]

    assert run_project_analysis.run(run_id) == "completed"

    detail = auth_client.get(f"/api/analyses/{run_id}/")
    assert detail.status_code == 200
    body = detail.json()
    assert body["status"] == AnalysisRun.Status.COMPLETED
    assert body["findings_count"] > 0
    assert body["analyzer_status"]["python_ast"]["status"] == "completed"

    findings = auth_client.get(f"/api/projects/{project.id}/findings/")
    assert findings.status_code == 200
    assert findings.json()["count"] > 0
    assert AWS_EXAMPLE_KEY not in findings.content.decode()


def test_second_run_is_rejected_while_one_is_active(auth_client, user, monkeypatch):
    monkeypatch.setattr("analysis.api.views.run_project_analysis", NoopTask())
    project = make_project(user)
    first = trigger(auth_client, project).json()

    response = trigger(auth_client, project)

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "analysis_in_progress"
    assert error["details"]["analysis_run_id"] == first["id"]


def test_empty_project_is_rejected(auth_client, user):
    project = make_empty_project(user)

    response = trigger(auth_client, project)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "project_empty"


def test_project_with_unfinished_import_is_rejected(auth_client, user):
    project = make_project(user)
    set_import_status(project, "pending")

    response = trigger(auth_client, project)

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "project_not_ready"


def test_queue_failure_returns_503_and_marks_run_failed(auth_client, user, monkeypatch):
    monkeypatch.setattr("analysis.api.views.run_project_analysis", FailingTask())
    project = make_project(user)

    response = trigger(auth_client, project)

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "analysis_unavailable"
    assert "secret" not in str(error)
    run = AnalysisRun.objects.get(project=project)
    assert run.status == AnalysisRun.Status.FAILED
    assert run.error == "Le service d'analyse est momentanément indisponible."


def test_stale_run_is_expired_before_creating_a_new_one(auth_client, user, monkeypatch):
    monkeypatch.setattr("analysis.api.views.run_project_analysis", NoopTask())
    project = make_project(user)
    old = make_run(project, user)
    AnalysisRun.objects.filter(id=old.id).update(created_at=timezone.now() - timedelta(days=1))

    response = trigger(auth_client, project)

    assert response.status_code == 202
    old.refresh_from_db()
    assert old.status == AnalysisRun.Status.FAILED
    assert AnalysisRun.objects.filter(project=project, status="pending").count() == 1


def test_project_owner_isolation(auth_client, user, other_user, monkeypatch):
    monkeypatch.setattr("analysis.api.views.run_project_analysis", NoopTask())
    project = make_project(user)
    run = make_run(project, user)
    stranger = other_client(other_user)

    assert stranger.post(f"/api/projects/{project.id}/analyses/").status_code == 404
    assert stranger.get(f"/api/projects/{project.id}/analyses/").status_code == 404
    assert stranger.get(f"/api/analyses/{run.id}/").status_code == 404


def test_invalid_status_filter_returns_400(auth_client, user):
    project = make_project(user)

    response = auth_client.get(f"/api/projects/{project.id}/analyses/?status=bogus")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_capabilities_expose_limits_and_disabled_external_tools(auth_client):
    response = auth_client.get("/api/analysis/capabilities/")

    assert response.status_code == 200
    body = response.json()
    names = {analyzer["name"] for analyzer in body["analyzers"]}
    assert {"detect_secrets", "python_ast", "javascript", "radon", "semgrep", "eslint"} <= names
    assert body["execution"]["project_code_executed"] is False
    assert body["execution"]["network_access"] is False
    assert "heuristiques" in body["disclaimer"]
    external = {item["name"]: item for item in body["analyzers"] if item["kind"] == "external"}
    assert external["semgrep"]["enabled"] is False
    assert external["eslint"]["enabled"] is False
    assert external["eslint"]["executes_project_code"] is False
    assert external["eslint"]["sandboxed"] is True
    assert external["semgrep"]["sandboxed"] is True
    assert external["sonarqube"]["enabled"] is False
    assert external["sonarqube"]["available"] is False
    assert external["sonarqube"]["requires_network"] is False
    assert external["sonarqube"]["executes_project_code"] is False
    assert body["execution"]["read_only_imports"] == []
    assert body["limits"]["max_findings"] > 0


def test_capabilities_expose_enabled_sonarqube_without_token(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "SONARQUBE_ENABLED", True)
    monkeypatch.setattr(settings, "SONARQUBE_URL", "https://sonar.example.com")
    monkeypatch.setattr(settings, "SONARQUBE_TOKEN", "sqa_do_not_leak")

    response = auth_client.get("/api/analysis/capabilities/")

    assert response.status_code == 200
    body = response.json()
    sonar = {item["name"]: item for item in body["analyzers"]}["sonarqube"]
    assert sonar["enabled"] is True
    assert sonar["available"] is True
    assert sonar["requires_network"] is True
    assert sonar["executes_project_code"] is False
    assert sonar["applies_to_all_files"] is True
    assert "sonarqube" in body["enabled_analyzers"]
    assert body["execution"]["network_access"] is True
    assert body["execution"]["read_only_imports"] == ["sonarqube"]
    assert body["execution"]["source_egress"] is False
    assert "sqa_do_not_leak" not in response.text


def test_capabilities_report_misconfigured_sonarqube(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "SONARQUBE_ENABLED", True)
    monkeypatch.setattr(settings, "SONARQUBE_URL", "http://sonar.internal")
    monkeypatch.setattr(settings, "SONARQUBE_ALLOW_INSECURE_HTTP", False)

    body = auth_client.get("/api/analysis/capabilities/").json()
    sonar = {item["name"]: item for item in body["analyzers"]}["sonarqube"]

    assert sonar["enabled"] is True
    assert sonar["available"] is False
    assert "HTTP" in sonar["reason"]
    assert "sonarqube" not in body["enabled_analyzers"]
    assert body["execution"]["network_access"] is False
