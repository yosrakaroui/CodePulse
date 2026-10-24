import pytest

from common.services import health as health_service


def test_liveness_needs_no_auth(client):
    response = client.get("/api/health/live/")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert "version" in body
    assert response["X-Request-ID"]


@pytest.mark.django_db
def test_readiness_checks_real_database_and_redis(client, monkeypatch):
    monkeypatch.setattr(health_service, "check_redis", lambda: {"status": "ok"})

    response = client.get("/api/health/ready/")

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["checks"]["database"] == {"status": "ok"}
    assert body["checks"]["redis"] == {"status": "ok"}
    assert set(body["checks"]) == {"database", "redis"}


@pytest.mark.django_db
def test_readiness_reports_degraded_without_redis(client, monkeypatch):
    monkeypatch.setattr(health_service, "check_redis", lambda: {"status": "unavailable"})

    response = client.get("/api/health/ready/")

    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "degraded"
    assert body["checks"]["redis"] == {"status": "unavailable"}


def test_readiness_does_not_leak_secrets(client, monkeypatch):
    monkeypatch.setattr(
        health_service,
        "check_redis",
        lambda: {"status": "unavailable"},
    )

    response = client.get("/api/health/ready/")

    lowered = response.content.decode().lower()
    assert "password" not in lowered
    assert "redis://" not in lowered
    assert "traceback" not in lowered
