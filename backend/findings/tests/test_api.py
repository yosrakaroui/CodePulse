from datetime import timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from analysis.tests.factories import make_run
from findings.models import Finding
from findings.services.ingest import store_findings
from findings.services.payloads import FindingPayload
from projects.tests.factories import make_project

pytestmark = pytest.mark.django_db

SECRET = "ghp_012345678901234567890123456789012345"


def other_client(other_user) -> APIClient:
    client = APIClient()
    client.force_authenticate(other_user)
    return client


def payload(
    *,
    rule_id="TEST-HIGH",
    severity="high",
    category="security",
    analyzer="python_ast",
    file_path="app.py",
    line_start=1,
    title="Titre",
    evidence="",
    metadata=None,
    sensitive=False,
) -> FindingPayload:
    return FindingPayload(
        analyzer=analyzer,
        rule_id=rule_id,
        category=category,
        severity=severity,
        confidence="medium",
        title=title,
        message="Message.",
        file_path=file_path,
        line_start=line_start,
        evidence=evidence,
        metadata=metadata or {},
        sensitive=sensitive,
    )


def add_findings(run, project, *payloads):
    store_findings(
        analysis_run_id=run.id,
        project_id=project.id,
        payloads=list(payloads),
    )


def build_project_with_history(user):
    project = make_project(user)
    old_run = make_run(project, user, status="completed")
    AnalysisRun = type(old_run)
    AnalysisRun.objects.filter(id=old_run.id).update(created_at=timezone.now() - timedelta(days=2))
    add_findings(old_run, project, payload(rule_id="OLD-LOW", severity="low"))

    latest_run = make_run(project, user, status="completed")
    AnalysisRun.objects.filter(id=latest_run.id).update(
        created_at=timezone.now() - timedelta(days=1)
    )
    add_findings(
        latest_run,
        project,
        payload(rule_id="LATEST-HIGH", file_path="app.py"),
        payload(
            rule_id="LATEST-LOW",
            severity="low",
            category="quality",
            analyzer="radon",
            file_path="web.js",
        ),
    )

    failed_run = make_run(project, user, status="failed")
    add_findings(failed_run, project, payload(rule_id="FAILED-HIGH"))
    return project, old_run, latest_run


def test_findings_endpoints_require_authentication(api_client, user):
    project = make_project(user)

    assert api_client.get(f"/api/projects/{project.id}/findings/").status_code == 401
    assert api_client.get("/api/findings/00000000-0000-0000-0000-000000000000/").status_code == 401


def test_default_list_returns_only_latest_completed_run(auth_client, user):
    project, _old_run, latest_run = build_project_with_history(user)

    response = auth_client.get(f"/api/projects/{project.id}/findings/")

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 2
    assert {item["rule_id"] for item in body["results"]} == {"LATEST-HIGH", "LATEST-LOW"}
    assert {item["analysis_run_id"] for item in body["results"]} == {str(latest_run.id)}
    assert body["results"][0]["severity"] == "high"


def test_include_history_returns_all_runs(auth_client, user):
    project, _old_run, _latest_run = build_project_with_history(user)

    response = auth_client.get(f"/api/projects/{project.id}/findings/?include_history=true")

    assert response.status_code == 200
    assert response.json()["count"] == 4


def test_filters_by_severity_category_analyzer_and_path(auth_client, user):
    project, _old_run, _latest_run = build_project_with_history(user)

    high = auth_client.get(f"/api/projects/{project.id}/findings/?severity=high").json()
    assert high["count"] == 1
    assert high["results"][0]["rule_id"] == "LATEST-HIGH"

    quality = auth_client.get(f"/api/projects/{project.id}/findings/?category=quality").json()
    assert quality["count"] == 1
    assert quality["results"][0]["rule_id"] == "LATEST-LOW"

    by_analyzer = auth_client.get(f"/api/projects/{project.id}/findings/?analyzer=radon").json()
    assert by_analyzer["count"] == 1

    by_path = auth_client.get(f"/api/projects/{project.id}/findings/?q=web").json()
    assert by_path["count"] == 1
    assert by_path["results"][0]["file_path"] == "web.js"


def test_run_filter_selects_a_specific_run(auth_client, user):
    project, old_run, _latest_run = build_project_with_history(user)

    response = auth_client.get(f"/api/projects/{project.id}/findings/?run={old_run.id}")

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert response.json()["results"][0]["rule_id"] == "OLD-LOW"


def test_run_from_another_project_is_not_visible(auth_client, user):
    project = make_project(user)
    other_project = make_project(user, name="Autre")
    other_run = make_run(other_project, user, status="completed")

    response = auth_client.get(f"/api/projects/{project.id}/findings/?run={other_run.id}")

    assert response.status_code == 404


def test_invalid_filter_is_rejected(auth_client, user):
    project = make_project(user)

    response = auth_client.get(f"/api/projects/{project.id}/findings/?severity=urgent")

    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"


def test_finding_detail(auth_client, user):
    project, _old_run, _latest_run = build_project_with_history(user)
    finding = Finding.objects.get(rule_id="LATEST-HIGH")

    response = auth_client.get(f"/api/findings/{finding.id}/")

    assert response.status_code == 200
    body = response.json()
    assert body["id"] == str(finding.id)
    assert body["rule_id"] == "LATEST-HIGH"
    assert body["project_id"] == str(project.id)


def test_findings_are_isolated_by_owner(auth_client, user, other_user):
    project, _old_run, _latest_run = build_project_with_history(user)
    finding = Finding.objects.get(rule_id="LATEST-HIGH")
    stranger = other_client(other_user)

    assert stranger.get(f"/api/projects/{project.id}/findings/").status_code == 404
    assert stranger.get(f"/api/findings/{finding.id}/").status_code == 404


def test_no_completed_run_returns_empty_list(auth_client, user):
    project = make_project(user)
    make_run(project, user, status="pending")

    response = auth_client.get(f"/api/projects/{project.id}/findings/")

    assert response.status_code == 200
    assert response.json()["count"] == 0


def test_sensitive_evidence_is_not_exposed_by_the_api(auth_client, user):
    project = make_project(user)
    run = make_run(project, user, status="completed")
    add_findings(
        run,
        project,
        payload(
            rule_id="SECRET-TEST",
            category="secrets",
            analyzer="detect_secrets",
            title="Secret potentiel",
            evidence=SECRET,
            metadata={"value": SECRET},
            sensitive=True,
        ),
    )

    response = auth_client.get(f"/api/projects/{project.id}/findings/")

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert SECRET not in response.content.decode()
    assert response.json()["results"][0]["evidence"].startswith("[valeur masquée")
