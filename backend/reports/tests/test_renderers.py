import pytest

from dashboard.tests.factories import add_findings, make_completed_run, payload
from projects.tests.factories import make_project
from reports.services.builder import build_report
from reports.services.renderers import render_html, render_pdf, report_filename

pytestmark = pytest.mark.django_db


def make_report(user):
    project = make_project(user, name="Rapport été — données")
    run = make_completed_run(project, user)
    add_findings(
        run,
        project,
        payload(
            rule_id="R-1",
            severity="medium",
            category="reliability",
            file_path="métier/été.py",
            title="Titre accentué",
        ),
    )
    return build_report(run)


def test_report_filename_is_slugified(user):
    report = make_report(user)

    name = report_filename(report, "pdf")

    assert name.startswith("rapport-rapport-ete-donnees-")
    assert name.endswith(".pdf")
    assert " " not in name
    assert "/" not in name


def test_report_filename_falls_back_when_slug_is_empty():
    report = {"project": {"name": "测试"}, "analysis": {}}

    assert report_filename(report, "html") == "rapport-projet-analyse.html"


def test_html_render_contains_limitations_without_scripts(user):
    html = render_html(make_report(user))

    assert html.startswith("<!doctype html>")
    assert "Limites de l'analyse" in html
    assert "<script" not in html
    assert "http://" not in html
    assert "https://" not in html


def test_pdf_render_produces_valid_pdf_bytes(user):
    pdf = render_pdf(make_report(user))

    assert pdf.startswith(b"%PDF-")
    assert b"%%EOF" in pdf[-2048:]
    assert len(pdf) > 2000
