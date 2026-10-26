from __future__ import annotations

from django.db.models import Case, Exists, IntegerField, OuterRef, Value, When
from django.shortcuts import get_object_or_404

from analysis.selectors.runs import latest_completed_run
from findings.models import Finding, FindingFavorite
from findings.services.payloads import SEVERITY_ORDER


def _with_favorite_flag(queryset, user):
    if user is None:
        return queryset
    return queryset.annotate(
        is_favorite=Exists(FindingFavorite.objects.filter(user=user, finding=OuterRef("pk")))
    )


def _ordered(queryset):
    rank = Case(
        *[
            When(severity=severity, then=Value(position))
            for severity, position in SEVERITY_ORDER.items()
        ],
        default=Value(len(SEVERITY_ORDER)),
        output_field=IntegerField(),
    )
    return queryset.annotate(severity_rank=rank).order_by(
        "severity_rank",
        "file_path",
        "line_start",
        "rule_id",
        "id",
    )


def findings_for_project(
    project,
    *,
    user=None,
    analysis_run=None,
    include_history: bool = False,
    severity: str | None = None,
    category: str | None = None,
    analyzer: str | None = None,
    query: str | None = None,
    favorite_only: bool = False,
):
    queryset = Finding.objects.filter(project=project)

    if analysis_run is not None:
        queryset = queryset.filter(analysis_run=analysis_run)
    elif not include_history:
        latest = latest_completed_run(project)
        if latest is None:
            return Finding.objects.none()
        queryset = queryset.filter(analysis_run=latest)

    if severity:
        queryset = queryset.filter(severity=severity)
    if category:
        queryset = queryset.filter(category=category)
    if analyzer:
        queryset = queryset.filter(analyzer=analyzer[:32])
    if query:
        queryset = queryset.filter(file_path__icontains=query[:200])

    queryset = _with_favorite_flag(queryset, user)
    if favorite_only:
        if user is None:
            return Finding.objects.none()
        queryset = queryset.filter(is_favorite=True)

    return _ordered(queryset)


def get_finding_for_user(user, finding_id) -> Finding:
    return get_object_or_404(
        _with_favorite_flag(Finding.objects.filter(project__owner=user), user),
        pk=finding_id,
    )


def get_finding_for_project(project, finding_id) -> Finding:
    return get_object_or_404(Finding.objects.filter(project=project), pk=finding_id)
