import pytest
from rest_framework.test import APIClient

from analysis.tests.factories import make_run
from findings.models import Finding, FindingFavorite
from findings.services.ingest import store_findings
from findings.services.payloads import FindingPayload
from projects.tests.factories import make_project

pytestmark = pytest.mark.django_db


def make_finding(project, run, *, rule_id="FAV-HIGH", severity="high", file_path="app.py"):
    store_findings(
        analysis_run_id=run.id,
        project_id=project.id,
        payloads=[
            FindingPayload(
                analyzer="python_ast",
                rule_id=rule_id,
                category="security",
                severity=severity,
                confidence="medium",
                title="Titre",
                message="Message.",
                file_path=file_path,
            )
        ],
    )
    return Finding.objects.get(rule_id=rule_id)


def build(user):
    project = make_project(user)
    old_run = make_run(project, user, status="completed")
    old_finding = make_finding(project, old_run, rule_id="OLD-HIGH")
    latest_run = make_run(project, user, status="completed")
    latest_finding = make_finding(project, latest_run, rule_id="LATEST-HIGH")
    return project, old_finding, latest_finding


def other_client(other_user) -> APIClient:
    client = APIClient()
    client.force_authenticate(other_user)
    return client


def test_favorite_endpoints_require_authentication(api_client, user):
    _project, _old, latest = build(user)

    assert api_client.post(f"/api/findings/{latest.id}/favorite/").status_code == 401
    assert api_client.delete(f"/api/findings/{latest.id}/favorite/").status_code == 401


def test_favorite_is_idempotent_and_visible_in_list_and_detail(auth_client, user):
    project, _old, latest = build(user)

    first = auth_client.post(f"/api/findings/{latest.id}/favorite/")
    second = auth_client.post(f"/api/findings/{latest.id}/favorite/")

    assert first.status_code == 200
    assert first.json() == {"finding_id": str(latest.id), "is_favorite": True}
    assert second.status_code == 200
    assert FindingFavorite.objects.filter(user=user, finding=latest).count() == 1

    detail = auth_client.get(f"/api/findings/{latest.id}/")
    assert detail.status_code == 200
    assert detail.json()["is_favorite"] is True

    listing = auth_client.get(f"/api/projects/{project.id}/findings/")
    assert listing.status_code == 200
    assert [item["is_favorite"] for item in listing.json()["results"]] == [True]


def test_unfavorite_is_idempotent(auth_client, user):
    _project, _old, latest = build(user)
    auth_client.post(f"/api/findings/{latest.id}/favorite/")

    first = auth_client.delete(f"/api/findings/{latest.id}/favorite/")
    second = auth_client.delete(f"/api/findings/{latest.id}/favorite/")

    assert first.status_code == 200
    assert first.json() == {"finding_id": str(latest.id), "is_favorite": False}
    assert second.status_code == 200
    assert FindingFavorite.objects.filter(user=user, finding=latest).count() == 0

    detail = auth_client.get(f"/api/findings/{latest.id}/")
    assert detail.json()["is_favorite"] is False


def test_favorites_filter_returns_only_marked_findings(auth_client, user):
    project, _old, latest = build(user)

    unfiltered = auth_client.get(f"/api/projects/{project.id}/findings/").json()
    assert unfiltered["count"] == 1
    assert unfiltered["results"][0]["is_favorite"] is False

    auth_client.post(f"/api/findings/{latest.id}/favorite/")
    filtered = auth_client.get(f"/api/projects/{project.id}/findings/?favorites=true").json()

    assert filtered["count"] == 1
    assert filtered["results"][0]["rule_id"] == "LATEST-HIGH"
    assert filtered["results"][0]["is_favorite"] is True


def test_favorites_filter_respects_the_history_scope(auth_client, user):
    project, old, _latest = build(user)
    auth_client.post(f"/api/findings/{old.id}/favorite/")

    default_scope = auth_client.get(f"/api/projects/{project.id}/findings/?favorites=true").json()
    history = auth_client.get(
        f"/api/projects/{project.id}/findings/?favorites=true&include_history=true"
    ).json()

    assert default_scope["count"] == 0
    assert history["count"] == 1
    assert history["results"][0]["rule_id"] == "OLD-HIGH"


def test_favorites_are_isolated_by_owner(auth_client, user, other_user):
    _project, _old, latest = build(user)
    auth_client.post(f"/api/findings/{latest.id}/favorite/")

    stranger = other_client(other_user)

    assert stranger.get(f"/api/findings/{latest.id}/").status_code == 404
    assert stranger.post(f"/api/findings/{latest.id}/favorite/").status_code == 404
    assert stranger.delete(f"/api/findings/{latest.id}/favorite/").status_code == 404
    assert FindingFavorite.objects.filter(user=other_user).count() == 0
    assert FindingFavorite.objects.filter(user=user, finding=latest).count() == 1


def test_favoriting_an_unknown_finding_returns_404(auth_client):
    response = auth_client.post("/api/findings/00000000-0000-0000-0000-000000000000/favorite/")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"
