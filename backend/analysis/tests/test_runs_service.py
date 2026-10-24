from datetime import timedelta

import pytest
from django.conf import settings
from django.utils import timezone

from analysis.models import AnalysisRun
from analysis.services.exceptions import AnalysisInProgress, AnalysisRejected
from analysis.services.runs import (
    STALE_ERROR,
    create_analysis_run,
    expire_stale_runs,
    mark_queue_failure,
)
from analysis.tests.factories import make_run
from projects.tests.factories import make_empty_project, make_project, set_import_status

pytestmark = pytest.mark.django_db


def test_create_run_returns_pending_run(user):
    project = make_project(user)

    run = create_analysis_run(project, user)

    assert run.status == AnalysisRun.Status.PENDING
    assert run.project_id == project.id
    assert run.requested_by_id == user.id


def test_second_run_is_rejected_while_one_is_active(user):
    project = make_project(user)
    first = create_analysis_run(project, user)

    with pytest.raises(AnalysisInProgress) as error:
        create_analysis_run(project, user)

    assert error.value.run_id == first.id


def test_empty_project_is_rejected(user):
    project = make_empty_project(user)

    with pytest.raises(AnalysisRejected) as error:
        create_analysis_run(project, user)

    assert error.value.code == "project_empty"


def test_unfinished_import_is_rejected(user):
    project = make_project(user)
    set_import_status(project, "pending")

    with pytest.raises(AnalysisRejected) as error:
        create_analysis_run(project, user)

    assert error.value.code == "project_not_ready"


def test_disabled_analyzers_are_rejected(user, monkeypatch):
    monkeypatch.setattr(settings, "ANALYSIS_ENABLED_ANALYZERS", [])
    project = make_project(user)

    with pytest.raises(AnalysisRejected) as error:
        create_analysis_run(project, user)

    assert error.value.code == "analysis_disabled"


def test_queue_failure_marks_run_failed(user):
    project = make_project(user)
    run = make_run(project, user)

    mark_queue_failure(run)

    run.refresh_from_db()
    assert run.status == AnalysisRun.Status.FAILED
    assert "indisponible" in run.error
    assert run.completed_at is not None


def test_expire_stale_pending_run(user):
    project = make_project(user)
    run = make_run(project, user)
    now = timezone.now()
    AnalysisRun.objects.filter(id=run.id).update(
        created_at=now - timedelta(seconds=settings.ANALYSIS_STALE_SECONDS + 60)
    )

    expired = expire_stale_runs(project.id, now=now)

    run.refresh_from_db()
    assert expired == 1
    assert run.status == AnalysisRun.Status.FAILED
    assert run.error == STALE_ERROR
    assert run.completed_at == now


def test_recent_run_is_not_expired(user):
    project = make_project(user)
    run = make_run(project, user)

    assert expire_stale_runs(project.id) == 0
    run.refresh_from_db()
    assert run.status == AnalysisRun.Status.PENDING


def test_expire_stale_running_run(user):
    project = make_project(user)
    run = make_run(project, user, status=AnalysisRun.Status.RUNNING)
    now = timezone.now()
    AnalysisRun.objects.filter(id=run.id).update(
        started_at=now - timedelta(seconds=settings.ANALYSIS_STALE_SECONDS + 60)
    )

    assert expire_stale_runs(project.id, now=now) == 1
    run.refresh_from_db()
    assert run.status == AnalysisRun.Status.FAILED
