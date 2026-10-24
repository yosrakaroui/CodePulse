from datetime import timedelta

import pytest
from django.utils import timezone

from analysis.tests.factories import make_run
from dashboard.tests.factories import add_findings, make_completed_run, payload
from projects.tests.factories import make_project

pytestmark = pytest.mark.django_db


def build_project_history(user):
    now = timezone.now()
    project = make_project(user, name="Projet comparé")
    previous = make_completed_run(
        project,
        user,
        completed_at=now - timedelta(days=2),
        created_at=now - timedelta(days=2),
        files_scanned=4,
    )
    add_findings(
        previous,
        project,
        payload(rule_id="PREV-HIGH", severity="high", file_path="app.py"),
        payload(
            rule_id="PREV-LOW",
            severity="low",
            category="quality",
            analyzer="radon",
            file_path="web.js",
        ),
    )
    latest = make_completed_run(
        project,
        user,
        completed_at=now - timedelta(days=1),
        created_at=now - timedelta(days=1),
        files_scanned=4,
    )
    add_findings(
        latest,
        project,
        payload(rule_id="LATEST-CRITICAL", severity="critical", file_path="app.py"),
        payload(rule_id="LATEST-MEDIUM", severity="medium", category="reliability"),
        payload(
            rule_id="LATEST-INFO",
            severity="info",
            category="quality",
            analyzer="radon",
            file_path="web.js",
        ),
    )
    return project, previous, latest


def test_project_dashboard_compares_latest_and_previous_runs(auth_client, user):
    project, previous, latest = build_project_history(user)

    response = auth_client.get(f"/api/projects/{project.id}/dashboard/")

    assert response.status_code == 200
    body = response.json()
    assert body["project"]["name"] == "Projet comparé"
    assert body["active_run"] is None

    latest_payload = body["latest_completed_run"]
    assert latest_payload["id"] == str(latest.id)
    assert latest_payload["findings_count"] == 3
    assert latest_payload["severity_counts"] == {
        "critical": 1,
        "high": 0,
        "medium": 1,
        "low": 0,
        "info": 1,
    }
    assert latest_payload["category_counts"] == {
        "security": 1,
        "secrets": 0,
        "quality": 1,
        "maintainability": 0,
        "reliability": 1,
    }
    assert latest_payload["analyzer_counts"] == {"python_ast": 2, "radon": 1}
    assert latest_payload["top_files"] == [
        {"file_path": "app.py", "count": 2},
        {"file_path": "web.js", "count": 1},
    ]

    previous_payload = body["previous_completed_run"]
    assert previous_payload["id"] == str(previous.id)
    assert previous_payload["findings_count"] == 2
    assert previous_payload["severity_counts"] == {
        "critical": 0,
        "high": 1,
        "medium": 0,
        "low": 1,
        "info": 0,
    }

    delta = body["delta"]
    assert delta["basis"] == "latest_vs_previous_completed"
    assert delta["comparable"] is True
    assert delta["findings"] == 1
    assert delta["severity"] == {
        "critical": 1,
        "high": -1,
        "medium": 1,
        "low": -1,
        "info": 1,
    }

    history = body["history"]
    assert history["completed_runs"] == 2
    assert history["runs_total"] == 2
    assert history["findings_observed"] == 5
    assert history["severity_counts"] == {
        "critical": 1,
        "high": 1,
        "medium": 1,
        "low": 1,
        "info": 1,
    }
    assert history["files_scanned"] == 8
    assert [run["id"] for run in history["timeline"]] == [
        str(latest.id),
        str(previous.id),
    ]


def test_project_dashboard_keeps_comparison_when_timeline_is_limited(auth_client, user):
    project, previous, latest = build_project_history(user)

    body = auth_client.get(f"/api/projects/{project.id}/dashboard/?timeline=1").json()

    assert len(body["history"]["timeline"]) == 1
    assert body["history"]["timeline"][0]["id"] == str(latest.id)
    assert body["previous_completed_run"]["id"] == str(previous.id)
    assert body["delta"] is not None
    assert body["delta"]["findings"] == 1


def test_comparison_is_not_marked_comparable_when_scope_differs(auth_client, user):
    project, previous, latest = build_project_history(user)
    AnalysisRun = type(latest)
    AnalysisRun.objects.filter(id=latest.id).update(files_scanned=5)
    latest.files_scanned = 5

    body = auth_client.get(f"/api/projects/{project.id}/dashboard/").json()

    assert body["delta"]["comparable"] is False


def test_truncated_run_makes_comparison_not_comparable(auth_client, user):
    project, previous, latest = build_project_history(user)
    AnalysisRun = type(latest)
    AnalysisRun.objects.filter(id=previous.id).update(truncated=True)

    body = auth_client.get(f"/api/projects/{project.id}/dashboard/").json()

    assert body["delta"]["comparable"] is False


def test_project_without_completed_run_returns_empty_dashboard(auth_client, user):
    project = make_project(user, name="Jamais analysé")
    active = make_run(project, user, status="running", files_scanned=0)

    response = auth_client.get(f"/api/projects/{project.id}/dashboard/")

    assert response.status_code == 200
    body = response.json()
    assert body["active_run"]["id"] == str(active.id)
    assert body["active_run"]["status"] == "running"
    assert body["latest_completed_run"] is None
    assert body["previous_completed_run"] is None
    assert body["delta"] is None
    assert body["history"]["completed_runs"] == 0
    assert body["history"]["findings_observed"] == 0
    assert body["history"]["timeline"] == []
    assert body["history"]["first_completed_at"] is None


def test_project_dashboard_is_isolated_by_owner(auth_client, user, other_user):
    foreign_project = make_project(other_user, name="Projet privé")

    response = auth_client.get(f"/api/projects/{foreign_project.id}/dashboard/")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_project_dashboard_rejects_invalid_timeline(auth_client, user):
    project = make_project(user)

    for value in ("0", "51", "abc"):
        response = auth_client.get(f"/api/projects/{project.id}/dashboard/?timeline={value}")
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "validation_error"
