import pytest
from django.apps import apps
from django.conf import settings

from analysis.models import AnalysisRun
from analysis.services.execution import (
    INTERNAL_ERROR,
    NO_ANALYZER_ERROR,
    NO_FILES_ERROR,
    execute_analysis_run,
)
from analysis.tasks import run_project_analysis
from analysis.tests.factories import make_run
from projects.tests.factories import make_project, make_source

pytestmark = pytest.mark.django_db

AWS_EXAMPLE_KEY = "AKIAIOSFODNN7EXAMPLE"


def vulnerable_project(user):
    content = (
        "def compute(value):\n"
        '    eval("1 + 1")\n'
        "    return value\n"
        "\n"
        f'AWS_ACCESS_KEY_ID = "{AWS_EXAMPLE_KEY}"\n'
    )
    return make_project(user, [make_source("app.py", content)])


def test_task_completes_run_and_stores_findings(user):
    project = vulnerable_project(user)
    run = make_run(project, user)

    result = run_project_analysis.run(str(run.id))

    assert result == "completed"
    run.refresh_from_db()
    assert run.status == AnalysisRun.Status.COMPLETED
    assert run.findings_count >= 2
    assert run.severity_counts["high"] >= 2
    assert run.files_scanned == 1
    assert run.duration_ms is not None
    assert run.analyzer_status["detect_secrets"]["status"] == "completed"
    assert run.analyzer_status["python_ast"]["status"] == "completed"

    Finding = apps.get_model("findings", "Finding")
    rows = list(Finding.objects.filter(analysis_run_id=run.id))
    assert rows
    assert not any(
        AWS_EXAMPLE_KEY
        in str((row.rule_id, row.title, row.message, row.remediation, row.evidence, row.metadata))
        for row in rows
    )
    assert AWS_EXAMPLE_KEY not in str(run.analyzer_status)
    assert AWS_EXAMPLE_KEY not in str(run.warnings)


def test_task_ignores_non_pending_run(user):
    project = vulnerable_project(user)
    run = make_run(project, user, status=AnalysisRun.Status.COMPLETED)

    assert run_project_analysis.run(str(run.id)) == "ignored"
    assert run.findings_count == 0


def test_task_ignores_missing_run(db):
    assert run_project_analysis.run("00000000-0000-0000-0000-000000000000") == "ignored"


def test_unexpected_error_is_hidden(user, monkeypatch):
    project = vulnerable_project(user)
    run = make_run(project, user)

    def fail(sources):
        raise RuntimeError("boom https://user:secret@internal.example")

    monkeypatch.setattr("analysis.services.execution.run_analysis", fail)

    assert execute_analysis_run(run.id) == "failed"

    run.refresh_from_db()
    assert run.status == AnalysisRun.Status.FAILED
    assert run.error == INTERNAL_ERROR
    assert "boom" not in run.error
    assert "secret" not in run.error
    assert run.findings_count == 0


def test_all_analyzers_failed_marks_run_failed(user, monkeypatch):
    monkeypatch.setattr(settings, "ANALYSIS_ENABLED_ANALYZERS", [])
    project = vulnerable_project(user)
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "failed"

    run.refresh_from_db()
    assert run.status == AnalysisRun.Status.FAILED
    assert run.error == NO_ANALYZER_ERROR
    assert run.findings_count == 0


def test_unavailable_selected_external_analyzer_does_not_fail_internal_analysis(user, monkeypatch):
    monkeypatch.setattr(settings, "SEMGREP_ENABLED", True)
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", False)
    project = vulnerable_project(user)
    run = make_run(
        project,
        user,
        requested_analyzers=["python_ast", "semgrep"],
    )

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert run.status == AnalysisRun.Status.COMPLETED
    assert run.analyzer_status["python_ast"]["status"] == "completed"
    assert run.analyzer_status["semgrep"]["status"] == "unavailable"
    assert run.analyzer_status["semgrep"]["reason"] == "sandbox_disabled"


def test_run_without_files_fails_safely(user):
    project = vulnerable_project(user)
    run = make_run(project, user)
    ProjectFile = apps.get_model("projects", "ProjectFile")
    ProjectFile.objects.filter(project_id=project.id).delete()

    assert execute_analysis_run(run.id) == "failed"

    run.refresh_from_db()
    assert run.status == AnalysisRun.Status.FAILED
    assert run.error == NO_FILES_ERROR
    assert run.completed_at is not None


def test_task_is_discovered_by_celery():
    from config.celery import app

    app.autodiscover_tasks(force=True)
    assert "analysis.run_project" in app.tasks
