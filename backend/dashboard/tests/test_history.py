from datetime import timedelta

import pytest
from django.apps import apps
from django.db.models import Count
from django.utils import timezone

from analysis.tests.factories import make_run
from dashboard.tests.factories import add_findings, make_completed_run, payload
from projects.tests.factories import make_project

pytestmark = pytest.mark.django_db

Finding = apps.get_model("findings", "Finding")


def build_history(user, other_user):
    now = timezone.now()
    project_a = make_project(user, name="Alpha")
    old_a = make_completed_run(
        project_a,
        user,
        completed_at=now - timedelta(days=10),
        created_at=now - timedelta(days=10),
        files_scanned=6,
    )
    add_findings(
        old_a,
        project_a,
        payload(rule_id="A-OLD-HIGH", severity="high"),
        payload(rule_id="A-OLD-LOW", severity="low", category="quality", analyzer="radon"),
    )
    middle_a = make_completed_run(
        project_a,
        user,
        completed_at=now - timedelta(days=5),
        created_at=now - timedelta(days=5),
        files_scanned=8,
    )
    add_findings(
        middle_a,
        project_a,
        payload(rule_id="A-MIDDLE-CRITICAL", severity="critical"),
    )
    failed_a = make_run(project_a, user, status="failed")
    add_findings(failed_a, project_a, payload(rule_id="A-FAILED-HIGH"))

    project_b = make_project(user, name="Beta")
    recent_b = make_completed_run(
        project_b,
        user,
        completed_at=now - timedelta(hours=1),
        created_at=now - timedelta(hours=1),
        files_scanned=3,
    )
    add_findings(
        recent_b,
        project_b,
        payload(rule_id="B-RECENT-MEDIUM", severity="medium"),
        payload(rule_id="B-RECENT-INFO", severity="info"),
    )

    project_c = make_project(user, name="Gamma")
    pending_c = make_run(project_c, user, status="pending")

    other_project = make_project(other_user, name="Projet d'autrui")
    other_run = make_completed_run(
        other_project,
        other_user,
        completed_at=now - timedelta(minutes=30),
        created_at=now - timedelta(minutes=30),
        files_scanned=50,
    )
    add_findings(other_run, other_project, payload(rule_id="OTHER-CRITICAL", severity="critical"))

    return {
        "project_a": project_a,
        "project_b": project_b,
        "project_c": project_c,
        "old_a": old_a,
        "middle_a": middle_a,
        "failed_a": failed_a,
        "recent_b": recent_b,
        "pending_c": pending_c,
        "other_project": other_project,
        "other_run": other_run,
    }


def test_history_requires_authentication(api_client):
    assert api_client.get("/api/dashboard/history/").status_code == 401


def test_history_lists_all_runs_of_the_user_with_pagination(auth_client, user, other_user):
    build_history(user, other_user)

    response = auth_client.get("/api/dashboard/history/")

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 5
    assert len(body["results"]) == 5
    assert body["next"] is None
    assert {run["project_name"] for run in body["results"]} == {"Alpha", "Beta", "Gamma"}
    assert "Projet d'autrui" not in response.content.decode()
    assert "OTHER-CRITICAL" not in response.content.decode()

    statuses = sorted(run["status"] for run in body["results"])
    assert statuses == ["completed", "completed", "completed", "failed", "pending"]

    assert body["filters"] == {
        "project": None,
        "status": None,
        "date_from": None,
        "date_to": None,
    }


def test_history_summary_is_consistent_with_stored_findings(auth_client, user, other_user):
    build_history(user, other_user)

    body = auth_client.get("/api/dashboard/history/").json()
    summary = body["summary"]

    assert summary["runs_total"] == 5
    assert summary["completed_runs"] == 3
    assert summary["failed_runs"] == 1
    assert summary["active_runs"] == 1
    assert summary["findings_observed"] == 5
    assert summary["files_scanned"] == 17
    assert summary["severity_counts"] == {
        "critical": 1,
        "high": 1,
        "medium": 1,
        "low": 1,
        "info": 1,
    }

    completed = Finding.objects.filter(analysis_run__status="completed", project__owner=user)
    assert summary["findings_observed"] == completed.count() == 5
    severity = {
        row["severity"]: row["count"]
        for row in completed.values("severity").annotate(count=Count("id"))
    }
    assert summary["severity_counts"] == {
        "critical": severity["critical"],
        "high": severity["high"],
        "medium": severity["medium"],
        "low": severity["low"],
        "info": severity["info"],
    }


def test_per_run_counts_are_read_from_findings_not_from_stored_aggregates(
    auth_client, user, other_user
):
    data = build_history(user, other_user)
    # Les agrégats JSON du run ne sont jamais alimentés par store_findings ;
    # le dashboard doit donc compter les findings réellement stockés.
    data["middle_a"].severity_counts = {}
    data["middle_a"].findings_count = 0
    data["middle_a"].save(update_fields=["severity_counts", "findings_count"])

    body = auth_client.get("/api/dashboard/history/").json()
    by_id = {run["id"]: run for run in body["results"]}

    middle = by_id[str(data["middle_a"].id)]
    assert middle["findings_count"] == 1
    assert middle["severity_counts"]["critical"] == 1
    assert sum(middle["severity_counts"].values()) == middle["findings_count"]


def test_history_project_filter(auth_client, user, other_user):
    data = build_history(user, other_user)

    body = auth_client.get(f"/api/dashboard/history/?project={data['project_a'].id}").json()

    assert body["count"] == 3
    assert {run["project_name"] for run in body["results"]} == {"Alpha"}
    assert body["filters"]["project"] == str(data["project_a"].id)
    assert body["summary"]["runs_total"] == 3
    assert body["summary"]["completed_runs"] == 2
    assert body["summary"]["findings_observed"] == 3
    assert body["summary"]["files_scanned"] == 14


def test_history_status_filter(auth_client, user, other_user):
    build_history(user, other_user)

    body = auth_client.get("/api/dashboard/history/?status=completed").json()

    assert body["count"] == 3
    assert {run["status"] for run in body["results"]} == {"completed"}
    assert body["summary"]["findings_observed"] == 5
    assert body["filters"]["status"] == "completed"


def test_history_date_filter_uses_created_at(auth_client, user, other_user):
    build_history(user, other_user)
    today = timezone.localdate()
    date_from = (today - timedelta(days=6)).isoformat()
    date_to = (today - timedelta(days=4)).isoformat()

    body = auth_client.get(
        f"/api/dashboard/history/?date_from={date_from}&date_to={date_to}"
    ).json()

    # Seule l'analyse d'Alpha créée il y a 5 jours est dans la fenêtre.
    assert body["count"] == 1
    assert body["results"][0]["status"] == "completed"
    assert body["summary"]["findings_observed"] == 1
    assert body["filters"]["date_from"] == date_from
    assert body["filters"]["date_to"] == date_to


def test_history_pagination_page_size(auth_client, user, other_user):
    build_history(user, other_user)

    first = auth_client.get("/api/dashboard/history/?page_size=2").json()
    second = auth_client.get("/api/dashboard/history/?page_size=2&page=2").json()

    assert first["count"] == 5
    assert len(first["results"]) == 2
    assert first["next"] is not None
    assert first["previous"] is None
    assert len(second["results"]) == 2
    assert second["previous"] is not None
    assert first["summary"] == second["summary"]


def test_history_rejects_invalid_filters(auth_client, user, other_user):
    data = build_history(user, other_user)

    responses = [
        auth_client.get("/api/dashboard/history/?status=urgent"),
        auth_client.get("/api/dashboard/history/?date_from=2026-10-10&date_to=2026-10-01"),
        auth_client.get("/api/dashboard/history/?date_from=not-a-date"),
        auth_client.get("/api/dashboard/history/?project=not-a-uuid"),
    ]
    for response in responses:
        assert response.status_code == 400
        assert response.json()["error"]["code"] == "validation_error"

    foreign = auth_client.get(f"/api/dashboard/history/?project={data['other_project'].id}")
    assert foreign.status_code == 404
    assert foreign.json()["error"]["code"] == "not_found"


def test_history_is_empty_without_runs(auth_client):
    response = auth_client.get("/api/dashboard/history/")

    assert response.status_code == 200
    body = response.json()
    assert body["count"] == 0
    assert body["results"] == []
    assert body["summary"]["runs_total"] == 0
    assert body["summary"]["findings_observed"] == 0
    assert body["summary"]["first_completed_at"] is None
