from datetime import timedelta

import pytest
from django.apps import apps
from django.db.models import Count
from django.utils import timezone

from analysis.tests.factories import make_run
from dashboard.tests.factories import add_findings, make_completed_run, payload
from projects.tests.factories import make_empty_project, make_project

pytestmark = pytest.mark.django_db

Finding = apps.get_model("findings", "Finding")


def build_dataset(user, other_user):
    now = timezone.now()

    project_a = make_project(user, name="Alpha")
    old_a = make_completed_run(
        project_a,
        user,
        completed_at=now - timedelta(days=3),
        created_at=now - timedelta(days=3),
        files_scanned=10,
    )
    add_findings(
        old_a,
        project_a,
        payload(rule_id="OLD-HIGH", severity="high"),
        payload(
            rule_id="OLD-LOW",
            severity="low",
            category="quality",
            analyzer="radon",
            file_path="web.js",
        ),
    )
    latest_a = make_completed_run(
        project_a,
        user,
        completed_at=now - timedelta(days=1),
        created_at=now - timedelta(days=1),
        files_scanned=12,
    )
    add_findings(
        latest_a,
        project_a,
        payload(rule_id="LATEST-CRITICAL", severity="critical"),
        payload(rule_id="LATEST-HIGH-1", severity="high"),
        payload(rule_id="LATEST-HIGH-2", severity="high"),
        payload(
            rule_id="LATEST-MEDIUM",
            severity="medium",
            category="reliability",
        ),
        payload(
            rule_id="LATEST-INFO",
            severity="info",
            category="quality",
            analyzer="radon",
            file_path="lib.js",
        ),
    )

    project_b = make_project(user, name="Beta")
    failed_b = make_run(project_b, user, status="failed", files_scanned=4)
    add_findings(
        failed_b,
        project_b,
        payload(rule_id="FAILED-CRITICAL", severity="critical"),
    )
    latest_b = make_completed_run(
        project_b,
        user,
        completed_at=now - timedelta(hours=2),
        created_at=now - timedelta(hours=3),
        files_scanned=5,
    )
    add_findings(
        latest_b,
        project_b,
        payload(
            rule_id="B-HIGH",
            analyzer="detect_secrets",
            category="secrets",
            file_path="config.py",
        ),
        payload(
            rule_id="B-LOW",
            severity="low",
            category="quality",
            analyzer="radon",
        ),
    )

    project_c = make_empty_project(user, name="Gamma")
    pending_c = make_run(project_c, user, status="pending")

    other_project = make_project(other_user, name="Autre")
    other_run = make_completed_run(
        other_project,
        other_user,
        completed_at=now - timedelta(hours=1),
        created_at=now - timedelta(hours=1),
        files_scanned=99,
    )
    add_findings(
        other_run,
        other_project,
        payload(rule_id="OTHER-CRITICAL", severity="critical"),
    )

    return {
        "project_a": project_a,
        "project_b": project_b,
        "project_c": project_c,
        "old_a": old_a,
        "latest_a": latest_a,
        "failed_b": failed_b,
        "latest_b": latest_b,
        "pending_c": pending_c,
        "other_run": other_run,
    }


def test_dashboard_endpoints_require_authentication(api_client, user):
    project = make_project(user)

    assert api_client.get("/api/dashboard/").status_code == 401
    assert api_client.get("/api/dashboard/history/").status_code == 401
    assert api_client.get(f"/api/projects/{project.id}/dashboard/").status_code == 401


def test_empty_dashboard_returns_zeros(auth_client):
    response = auth_client.get("/api/dashboard/")

    assert response.status_code == 200
    body = response.json()
    assert body["projects"] == {
        "total": 0,
        "ready": 0,
        "importing": 0,
        "failed": 0,
        "analyzed": 0,
        "unanalyzed": 0,
    }
    assert body["current"]["findings_total"] == 0
    assert body["current"]["analyzed_projects"] == 0
    assert body["current"]["last_completed_at"] is None
    assert body["history"]["runs_total"] == 0
    assert body["history"]["findings_observed"] == 0
    assert body["history"]["first_completed_at"] is None
    assert body["recent_runs"] == []
    assert body["trend"]["points"] == []
    assert body["trend"]["days"] == 30


def test_current_uses_latest_completed_run_per_project_and_matches_database(
    auth_client, user, other_user
):
    data = build_dataset(user, other_user)

    response = auth_client.get("/api/dashboard/")

    assert response.status_code == 200
    body = response.json()
    current = body["current"]
    assert current["scope"] == "latest_completed_run_per_project"
    assert current["analyzed_projects"] == 2
    assert current["findings_total"] == 7
    assert current["severity_counts"] == {
        "critical": 1,
        "high": 3,
        "medium": 1,
        "low": 1,
        "info": 1,
    }

    latest_ids = [data["latest_a"].id, data["latest_b"].id]
    rows = Finding.objects.filter(analysis_run_id__in=latest_ids)
    assert current["findings_total"] == rows.count()
    db_severity = {
        row["severity"]: row["count"] for row in rows.values("severity").annotate(count=Count("id"))
    }
    assert current["severity_counts"] == db_severity
    # L'ancienne analyse de Alpha et l'analyse échouée de Beta sont exclues.
    assert rows.count() < Finding.objects.filter(project__owner=user).count()
    assert rows.count() == 7

    assert current["category_counts"] == {
        "security": 3,
        "secrets": 1,
        "quality": 2,
        "maintainability": 0,
        "reliability": 1,
    }
    assert current["analyzer_counts"] == {
        "python_ast": 4,
        "radon": 2,
        "detect_secrets": 1,
    }
    assert current["files_scanned"] == 17
    assert current["last_completed_at"] is not None


def test_history_counts_only_completed_runs_without_deduplication(auth_client, user, other_user):
    build_dataset(user, other_user)

    body = auth_client.get("/api/dashboard/").json()
    history = body["history"]

    assert history["scope"] == "all_completed_runs"
    assert history["runs_total"] == 5
    assert history["completed_runs"] == 3
    assert history["failed_runs"] == 1
    assert history["active_runs"] == 1
    assert history["findings_observed"] == 9
    assert history["severity_counts"] == {
        "critical": 1,
        "high": 4,
        "medium": 1,
        "low": 2,
        "info": 1,
    }
    assert history["files_scanned"] == 27
    assert history["first_completed_at"] is not None
    assert history["last_completed_at"] is not None

    completed_ids = Finding.objects.filter(analysis_run__status="completed", project__owner=user)
    assert history["findings_observed"] == completed_ids.count() == 9
    # L'analyse échouée contient bien un finding stocké, mais il reste hors historique.
    assert Finding.objects.filter(project__owner=user).count() == 10


def test_project_counts_distinguish_analyzed_and_unanalyzed(auth_client, user, other_user):
    build_dataset(user, other_user)

    body = auth_client.get("/api/dashboard/").json()

    assert body["projects"] == {
        "total": 3,
        "ready": 3,
        "importing": 0,
        "failed": 0,
        "analyzed": 2,
        "unanalyzed": 1,
    }


def test_recent_runs_include_every_status_with_real_finding_counts(auth_client, user, other_user):
    data = build_dataset(user, other_user)

    response = auth_client.get("/api/dashboard/?recent=2")

    assert response.status_code == 200
    body = response.json()
    assert len(body["recent_runs"]) == 2
    by_id = {run["id"]: run for run in body["recent_runs"]}
    assert set(by_id) == {str(data["pending_c"].id), str(data["failed_b"].id)}

    failed = by_id[str(data["failed_b"].id)]
    assert failed["status"] == "failed"
    assert failed["findings_count"] == 1
    assert failed["severity_counts"]["critical"] == 1
    assert failed["project_name"] == "Beta"
    assert failed["completed_at"] is None


def test_recent_runs_default_limit_and_payload_shape(auth_client, user, other_user):
    build_dataset(user, other_user)

    body = auth_client.get("/api/dashboard/").json()

    assert len(body["recent_runs"]) == 5
    run = body["recent_runs"][0]
    assert set(run) == {
        "id",
        "project_id",
        "project_name",
        "status",
        "findings_count",
        "severity_counts",
        "files_scanned",
        "duration_ms",
        "truncated",
        "error",
        "created_at",
        "started_at",
        "completed_at",
    }
    for item in body["recent_runs"]:
        assert item["findings_count"] == sum(item["severity_counts"].values())


def test_trend_aggregates_completed_runs_and_findings_by_day(auth_client, user, other_user):
    build_dataset(user, other_user)

    body = auth_client.get("/api/dashboard/?trend_days=30").json()
    trend = body["trend"]

    assert trend["days"] == 30
    assert trend["scope"] == "history"
    assert trend["points"]
    assert sum(point["completed_runs"] for point in trend["points"]) == 3
    assert sum(point["findings_observed"] for point in trend["points"]) == 9
    assert sum(sum(point["severity_counts"].values()) for point in trend["points"]) == 9
    for point in trend["points"]:
        assert set(point) == {
            "date",
            "completed_runs",
            "findings_observed",
            "severity_counts",
        }


def test_trend_excludes_runs_older_than_the_window(auth_client, user):
    now = timezone.now()
    project = make_project(user, name="Historique long")
    recent_run = make_completed_run(
        project,
        user,
        completed_at=now - timedelta(days=2),
        created_at=now - timedelta(days=2),
    )
    add_findings(recent_run, project, payload(rule_id="RECENT-HIGH"))
    old_run = make_completed_run(
        project,
        user,
        completed_at=now - timedelta(days=20),
        created_at=now - timedelta(days=20),
    )
    add_findings(
        old_run,
        project,
        payload(rule_id="OLD-HIGH-1"),
        payload(rule_id="OLD-HIGH-2"),
    )

    week = auth_client.get("/api/dashboard/?trend_days=7").json()["trend"]
    month = auth_client.get("/api/dashboard/?trend_days=30").json()["trend"]

    assert sum(point["completed_runs"] for point in week["points"]) == 1
    assert sum(point["findings_observed"] for point in week["points"]) == 1
    assert sum(point["completed_runs"] for point in month["points"]) == 2
    assert sum(point["findings_observed"] for point in month["points"]) == 3


def test_invalid_overview_query_parameters_are_rejected(auth_client):
    for url in (
        "/api/dashboard/?recent=0",
        "/api/dashboard/?recent=51",
        "/api/dashboard/?trend_days=6",
        "/api/dashboard/?trend_days=91",
        "/api/dashboard/?recent=abc",
    ):
        response = auth_client.get(url)
        assert response.status_code == 400, url
        assert response.json()["error"]["code"] == "validation_error"


def test_dashboard_is_isolated_by_owner(auth_client, user, other_user):
    build_dataset(user, other_user)

    response = auth_client.get("/api/dashboard/")

    assert response.status_code == 200
    assert "Autre" not in response.content.decode()
    assert "OTHER-CRITICAL" not in response.content.decode()
    assert response.json()["projects"]["total"] == 3
    assert response.json()["current"]["findings_total"] == 7
