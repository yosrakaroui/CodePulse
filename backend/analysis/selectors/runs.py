from django.db.models import Count, F, Max, Min, Q, Sum
from django.db.models.functions import TruncDate
from django.shortcuts import get_object_or_404

from analysis.models import AnalysisRun


def runs_for_project(project, *, status: str | None = None):
    queryset = AnalysisRun.objects.filter(project=project)
    if status:
        queryset = queryset.filter(status=status)
    return queryset


def runs_for_user(
    user,
    *,
    project=None,
    status: str | None = None,
    date_from=None,
    date_to=None,
):
    queryset = AnalysisRun.objects.filter(project__owner=user).select_related("project")
    if project is not None:
        queryset = queryset.filter(project=project)
    if status:
        queryset = queryset.filter(status=status)
    if date_from is not None:
        queryset = queryset.filter(created_at__date__gte=date_from)
    if date_to is not None:
        queryset = queryset.filter(created_at__date__lte=date_to)
    return queryset.order_by("-created_at", "-id")


def latest_completed_runs_for_user(user):
    return (
        AnalysisRun.objects.filter(
            project__owner=user,
            status=AnalysisRun.Status.COMPLETED,
        )
        .select_related("project")
        .order_by(
            "project_id",
            F("completed_at").desc(nulls_last=True),
            "-created_at",
            "-id",
        )
        .distinct("project_id")
    )


def recent_completed_runs_for_project(project, *, limit: int = 20) -> list[AnalysisRun]:
    return list(
        AnalysisRun.objects.filter(
            project=project,
            status=AnalysisRun.Status.COMPLETED,
        )
        .select_related("project")
        .order_by(F("completed_at").desc(nulls_last=True), "-created_at", "-id")[:limit]
    )


def recent_runs_for_user(user, *, limit: int = 10) -> list[AnalysisRun]:
    return list(
        AnalysisRun.objects.filter(project__owner=user)
        .select_related("project")
        .order_by("-created_at", "-id")[:limit]
    )


def run_status_counts(queryset) -> dict[str, int]:
    return queryset.aggregate(
        runs_total=Count("id"),
        completed_runs=Count(
            "id",
            filter=Q(status=AnalysisRun.Status.COMPLETED),
        ),
        failed_runs=Count(
            "id",
            filter=Q(status=AnalysisRun.Status.FAILED),
        ),
        active_runs=Count(
            "id",
            filter=Q(
                status__in=[
                    AnalysisRun.Status.PENDING,
                    AnalysisRun.Status.RUNNING,
                ]
            ),
        ),
    )


def completed_run_totals(queryset) -> dict:
    return queryset.aggregate(
        files_scanned=Sum("files_scanned"),
        first_completed_at=Min("completed_at"),
        last_completed_at=Max("completed_at"),
    )


def completed_runs_by_day_for_user(user, *, since):
    return (
        AnalysisRun.objects.filter(
            project__owner=user,
            status=AnalysisRun.Status.COMPLETED,
            completed_at__gte=since,
        )
        .annotate(day=TruncDate("completed_at"))
        .values("day")
        .annotate(runs=Count("id"))
        .order_by("day")
    )


def get_run_for_user(user, run_id) -> AnalysisRun:
    return get_object_or_404(
        AnalysisRun.objects.filter(project__owner=user),
        pk=run_id,
    )


def get_run_for_project(project, run_id) -> AnalysisRun:
    return get_object_or_404(AnalysisRun.objects.filter(project=project), pk=run_id)


def active_run_for_project(project) -> AnalysisRun | None:
    return (
        AnalysisRun.objects.filter(
            project=project,
            status__in=[AnalysisRun.Status.PENDING, AnalysisRun.Status.RUNNING],
        )
        .order_by("-created_at")
        .first()
    )


def latest_completed_run(project) -> AnalysisRun | None:
    return (
        AnalysisRun.objects.filter(project=project, status=AnalysisRun.Status.COMPLETED)
        .order_by("-created_at")
        .first()
    )
