from __future__ import annotations

from collections.abc import Iterable

from django.db.models import Count
from django.db.models.functions import TruncDate

from findings.models import Finding
from findings.services.payloads import CATEGORY_CHOICES, SEVERITY_CHOICES

SEVERITY_VALUES = tuple(value for value, _label in SEVERITY_CHOICES)
CATEGORY_VALUES = tuple(value for value, _label in CATEGORY_CHOICES)


def _base_queryset(
    *,
    user=None,
    project=None,
    run_ids=None,
    completed_only: bool = False,
    since=None,
):
    queryset = Finding.objects.all()
    if user is not None:
        queryset = queryset.filter(project__owner=user)
    if project is not None:
        queryset = queryset.filter(project=project)
    if run_ids is not None:
        queryset = queryset.filter(analysis_run_id__in=run_ids)
    if completed_only:
        queryset = queryset.filter(analysis_run__status="completed")
    if since is not None:
        queryset = queryset.filter(analysis_run__completed_at__gte=since)
    return queryset


def _zero_severities() -> dict[str, int]:
    return {value: 0 for value in SEVERITY_VALUES}


def _zero_categories() -> dict[str, int]:
    return {value: 0 for value in CATEGORY_VALUES}


def severity_counts(
    *, user=None, project=None, run_ids=None, completed_only=False
) -> dict[str, int]:
    counts = _zero_severities()
    rows = (
        _base_queryset(
            user=user,
            project=project,
            run_ids=run_ids,
            completed_only=completed_only,
        )
        .values("severity")
        .annotate(count=Count("id"))
    )
    for row in rows:
        if row["severity"] in counts:
            counts[row["severity"]] = row["count"]
    return counts


def category_counts(
    *, user=None, project=None, run_ids=None, completed_only=False
) -> dict[str, int]:
    counts = _zero_categories()
    rows = (
        _base_queryset(
            user=user,
            project=project,
            run_ids=run_ids,
            completed_only=completed_only,
        )
        .values("category")
        .annotate(count=Count("id"))
    )
    for row in rows:
        if row["category"] in counts:
            counts[row["category"]] = row["count"]
    return counts


def analyzer_counts(
    *, user=None, project=None, run_ids=None, completed_only=False
) -> dict[str, int]:
    rows = (
        _base_queryset(
            user=user,
            project=project,
            run_ids=run_ids,
            completed_only=completed_only,
        )
        .values("analyzer")
        .annotate(count=Count("id"))
        .order_by("-count", "analyzer")
    )
    return {row["analyzer"]: row["count"] for row in rows}


def top_files(*, user=None, project=None, run_ids=None, limit: int = 5) -> list[dict]:
    bounded_limit = max(1, min(int(limit), 20))
    rows = (
        _base_queryset(user=user, project=project, run_ids=run_ids)
        .values("file_path")
        .annotate(count=Count("id"))
        .order_by("-count", "file_path")[:bounded_limit]
    )
    return [{"file_path": row["file_path"], "count": row["count"]} for row in rows]


def severity_counts_by_run(run_ids: Iterable) -> dict:
    run_id_list = list(run_ids)
    counts = {run_id: _zero_severities() for run_id in run_id_list}
    if not run_id_list:
        return counts
    rows = (
        Finding.objects.filter(analysis_run_id__in=run_id_list)
        .values("analysis_run_id", "severity")
        .annotate(count=Count("id"))
    )
    for row in rows:
        run_counts = counts.get(row["analysis_run_id"])
        if run_counts is not None and row["severity"] in run_counts:
            run_counts[row["severity"]] = row["count"]
    return counts


def daily_severity_counts(*, user=None, since) -> dict:
    rows = (
        _base_queryset(user=user, completed_only=True, since=since)
        .annotate(day=TruncDate("analysis_run__completed_at"))
        .values("day", "severity")
        .annotate(count=Count("id"))
        .order_by("day")
    )
    counts: dict = {}
    for row in rows:
        day = row["day"]
        bucket = counts.setdefault(day, _zero_severities())
        if row["severity"] in bucket:
            bucket[row["severity"]] = row["count"]
    return counts
