import pytest
from django.apps import apps
from django.db import IntegrityError, transaction

from analysis.models import AnalysisRun
from analysis.tests.factories import make_run
from projects.tests.factories import make_project

pytestmark = pytest.mark.django_db


def test_only_one_active_run_per_project(user):
    project = make_project(user)
    make_run(project, user)

    with pytest.raises(IntegrityError):
        with transaction.atomic():
            make_run(project, user)

    AnalysisRun.objects.filter(project=project).update(status=AnalysisRun.Status.FAILED)
    second = make_run(project, user)
    assert second.status == AnalysisRun.Status.PENDING


def test_deleting_project_cascades_runs_and_findings(user):
    project = make_project(user)
    run = make_run(project, user)
    Finding = apps.get_model("findings", "Finding")
    Finding.objects.create(
        project=project,
        analysis_run=run,
        analyzer="test",
        rule_id="TEST",
        category="quality",
        severity="low",
        confidence="high",
        title="Test",
        message="Test",
        file_path="app.py",
        fingerprint="a" * 64,
    )

    project.delete()

    assert AnalysisRun.objects.count() == 0
    assert Finding.objects.count() == 0


def test_run_string_contains_status(user):
    project = make_project(user)
    run = make_run(project, user)

    assert "pending" in str(run)
