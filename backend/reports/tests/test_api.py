import uuid

import pytest
from rest_framework.test import APIClient

from analysis.tests.factories import make_run
from dashboard.tests.factories import add_findings, make_completed_run, payload
from findings.services.payloads import FindingPayload
from projects.tests.factories import make_project
from reports.api.views import HTML_CSP

pytestmark = pytest.mark.django_db

JSON_SUFFIX = "report/"
HTML_SUFFIX = "report.html"
PDF_SUFFIX = "report.pdf"


def json_url(run):
    return f"/api/analyses/{run.id}/{JSON_SUFFIX}"


def html_url(run):
    return f"/api/analyses/{run.id}/{HTML_SUFFIX}"


def pdf_url(run):
    return f"/api/analyses/{run.id}/{PDF_SUFFIX}"


def make_report_data(user, *, name="Projet rapport"):
    project = make_project(user, name=name)
    run = make_completed_run(project, user, files_scanned=4, duration_ms=120)
    add_findings(
        run,
        project,
        payload(
            rule_id="RPT-CRITICAL",
            severity="critical",
            category="security",
            file_path="app.py",
            title="Clé exposée",
        ),
        payload(
            rule_id="RPT-LOW",
            severity="low",
            category="quality",
            analyzer="radon",
            file_path="web.js",
            title="Complexité élevée",
        ),
    )
    return project, run


def client_for(user):
    client = APIClient()
    client.force_authenticate(user)
    return client


@pytest.mark.parametrize("suffix", [JSON_SUFFIX, HTML_SUFFIX, PDF_SUFFIX])
def test_report_endpoints_require_authentication(api_client, user, suffix):
    _, run = make_report_data(user)

    response = api_client.get(f"/api/analyses/{run.id}/{suffix}")

    assert response.status_code == 401


def test_json_report_is_owner_only_and_matches_stored_findings(auth_client, user):
    project, run = make_report_data(user)
    run.findings_count = 999
    run.save(update_fields=["findings_count"])

    response = auth_client.get(json_url(run))

    assert response.status_code == 200
    assert response["Content-Type"].startswith("application/json")
    assert response["Cache-Control"] == "private, no-store, max-age=0"
    assert response["Pragma"] == "no-cache"
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Content-Disposition"].startswith("inline;")
    assert response["Content-Disposition"].endswith('.json"')

    body = response.json()
    assert body["schema_version"] == "1.0"
    assert body["project"]["id"] == str(project.id)
    assert body["project"]["name"] == "Projet rapport"
    assert body["analysis"]["id"] == str(run.id)
    assert body["analysis"]["status"] == "completed"
    assert body["summary"]["findings_total"] == 2
    assert body["summary"]["severity_counts"]["critical"] == 1
    assert body["summary"]["severity_counts"]["low"] == 1
    assert [finding["rule_id"] for finding in body["findings"]] == [
        "RPT-CRITICAL",
        "RPT-LOW",
    ]
    assert body["limitations"]["items"]
    assert body["limitations"]["scope"] == "stored_findings_of_one_analysis"


def test_html_report_is_escaped_and_self_contained(auth_client, user):
    _, run = make_report_data(user, name="<script>alert('projet')</script>")
    project = run.project
    add_findings(
        run,
        project,
        payload(
            rule_id="XSS-1",
            severity="high",
            category="security",
            file_path="evil.html",
            title="<img src=x onerror=alert(1)>",
        ),
    )

    response = auth_client.get(html_url(run))

    assert response.status_code == 200
    assert response["Content-Type"] == "text/html; charset=utf-8"
    assert response["Content-Security-Policy"] == HTML_CSP
    assert response["Cache-Control"] == "private, no-store, max-age=0"
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Content-Disposition"].startswith("inline;")
    assert response["Content-Language"] == "fr"

    html = response.content.decode("utf-8")
    assert "<script" not in html
    assert "<img" not in html
    assert "&lt;script&gt;" in html
    assert "&lt;img" in html
    assert "Limites de l'analyse" in html
    assert "http://" not in html
    assert "https://" not in html


def test_pdf_report_is_generated_locally(auth_client, user):
    _, run = make_report_data(user)

    response = auth_client.get(pdf_url(run))

    assert response.status_code == 200
    assert response["Content-Type"] == "application/pdf"
    assert response["Cache-Control"] == "private, no-store, max-age=0"
    assert response["Content-Disposition"].startswith("attachment;")
    assert response["Content-Disposition"].endswith('.pdf"')
    assert response.content.startswith(b"%PDF-")
    assert b"%%EOF" in response.content[-2048:]
    assert len(response.content) > 2000


@pytest.mark.parametrize("suffix", [JSON_SUFFIX, HTML_SUFFIX, PDF_SUFFIX])
def test_report_of_another_user_is_hidden(user, other_user, suffix):
    _, run = make_report_data(user)

    response = client_for(other_user).get(f"/api/analyses/{run.id}/{suffix}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize("suffix", [JSON_SUFFIX, HTML_SUFFIX, PDF_SUFFIX])
def test_unknown_analysis_returns_404(auth_client, suffix):
    response = auth_client.get(f"/api/analyses/{uuid.uuid4()}/{suffix}")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.parametrize("status", ["pending", "running", "failed"])
@pytest.mark.parametrize("suffix", [JSON_SUFFIX, HTML_SUFFIX, PDF_SUFFIX])
def test_report_requires_a_completed_analysis(auth_client, user, status, suffix):
    project = make_project(user)
    run = make_run(project, user, status=status)

    response = auth_client.get(f"/api/analyses/{run.id}/{suffix}")

    assert response.status_code == 409
    body = response.json()
    assert body["error"]["code"] == "report_not_ready"
    assert body["error"]["details"] == {
        "analysis_run_id": str(run.id),
        "status": status,
    }


def test_build_failure_returns_generic_error(auth_client, user, monkeypatch):
    _, run = make_report_data(user)

    def boom(_run):
        raise RuntimeError("détail interne à ne pas exposer")

    monkeypatch.setattr("reports.api.views.build_report", boom)

    response = auth_client.get(json_url(run))

    assert response.status_code == 500
    body = response.json()
    assert body["error"]["code"] == "report_generation_failed"
    assert "détail interne" not in response.content.decode("utf-8")


def test_pdf_render_failure_returns_generic_error(auth_client, user, monkeypatch):
    _, run = make_report_data(user)

    def boom(_report):
        raise RuntimeError("détail interne à ne pas exposer")

    monkeypatch.setattr("reports.api.views.render_pdf", boom)

    response = auth_client.get(pdf_url(run))

    assert response.status_code == 500
    assert response.json()["error"]["code"] == "report_generation_failed"
    assert "détail interne" not in response.content.decode("utf-8")


def test_reports_do_not_leak_secret_evidence(auth_client, user):
    project = make_project(user, name="Projet secret")
    run = make_completed_run(project, user)
    add_findings(
        run,
        project,
        FindingPayload(
            analyzer="detect_secrets",
            rule_id="SECRET-1",
            category="secrets",
            severity="critical",
            confidence="high",
            title="Clé AWS détectée",
            message="Une clé AWS a été détectée.",
            file_path="settings.py",
            evidence="AKIAIOSFODNN7EXAMPLE",
        ),
    )

    json_response = auth_client.get(json_url(run))
    pdf_response = auth_client.get(pdf_url(run))

    assert json_response.status_code == 200
    assert pdf_response.status_code == 200
    assert b"AKIA" not in pdf_response.content
    body = json_response.json()
    assert "AKIA" not in json_response.content.decode("utf-8")
    assert body["findings"][0]["evidence"] == "***"
