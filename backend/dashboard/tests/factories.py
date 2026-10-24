from datetime import timedelta

from django.apps import apps
from django.utils import timezone

from analysis.tests.factories import make_run
from findings.services.ingest import store_findings
from findings.services.payloads import FindingPayload


def payload(
    *,
    rule_id="DASH-HIGH",
    severity="high",
    category="security",
    analyzer="python_ast",
    file_path="app.py",
    title="Titre",
) -> FindingPayload:
    return FindingPayload(
        analyzer=analyzer,
        rule_id=rule_id,
        category=category,
        severity=severity,
        confidence="medium",
        title=title,
        message="Message.",
        file_path=file_path,
    )


def add_findings(run, project, *payloads) -> None:
    store_findings(
        analysis_run_id=run.id,
        project_id=project.id,
        payloads=list(payloads),
    )


def make_completed_run(
    project,
    user,
    *,
    completed_at=None,
    created_at=None,
    files_scanned=3,
    truncated=False,
    **kwargs,
):
    completed_at = completed_at or timezone.now()
    run = make_run(
        project,
        user,
        status="completed",
        files_scanned=files_scanned,
        truncated=truncated,
        completed_at=completed_at,
        started_at=completed_at - timedelta(minutes=1),
        **kwargs,
    )
    if created_at is not None:
        AnalysisRun = apps.get_model("analysis", "AnalysisRun")
        AnalysisRun.objects.filter(id=run.id).update(created_at=created_at)
        run.created_at = created_at
    return run
