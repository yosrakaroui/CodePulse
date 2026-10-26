from __future__ import annotations

from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from analysis.models import AnalysisRun
from analysis.selectors.runs import active_run_for_project
from analysis.services.exceptions import AnalysisInProgress, AnalysisRejected
from analysis.services.registry import enabled_specs

STALE_ERROR = "L'exécution a été interrompue ou a dépassé le délai maximal."


def expire_stale_runs(project_id, *, now=None) -> int:
    now = now or timezone.now()
    cutoff = now - timedelta(seconds=settings.ANALYSIS_STALE_SECONDS)
    stale = Q(status=AnalysisRun.Status.PENDING, created_at__lt=cutoff) | (
        Q(status=AnalysisRun.Status.RUNNING)
        & (Q(started_at__lt=cutoff) | Q(started_at__isnull=True, created_at__lt=cutoff))
    )
    return (
        AnalysisRun.objects.filter(project_id=project_id)
        .filter(stale)
        .update(
            status=AnalysisRun.Status.FAILED,
            error=STALE_ERROR,
            completed_at=now,
        )
    )


def mark_queue_failure(run: AnalysisRun) -> None:
    AnalysisRun.objects.filter(id=run.id).update(
        status=AnalysisRun.Status.FAILED,
        error="Le service d'analyse est momentanément indisponible.",
        completed_at=timezone.now(),
    )


def create_analysis_run(project, user, *, analyzers: list[str] | None = None) -> AnalysisRun:
    if getattr(project, "import_status", "") != "completed":
        raise AnalysisRejected(
            "Le projet n'est pas prêt : son import doit être terminé.",
            code="project_not_ready",
        )
    if not getattr(project, "files_count", 0):
        raise AnalysisRejected(
            "Le projet ne contient aucun fichier à analyser.",
            code="project_empty",
        )
    if not enabled_specs() and not analyzers:
        raise AnalysisRejected("Aucun analyseur n'est activé.", code="analysis_disabled")

    expire_stale_runs(project.id)
    active = active_run_for_project(project)
    if active is not None:
        raise AnalysisInProgress(active.id)

    try:
        with transaction.atomic():
            return AnalysisRun.objects.create(
                project=project,
                requested_by=user,
                requested_analyzers=list(analyzers or []),
            )
    except IntegrityError as exc:
        active = active_run_for_project(project)
        if active is not None:
            raise AnalysisInProgress(active.id) from exc
        raise
