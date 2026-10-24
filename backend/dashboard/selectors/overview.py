from __future__ import annotations

from datetime import timedelta

from django.utils import timezone

from analysis.selectors.runs import (
    active_run_for_project,
    completed_run_totals,
    completed_runs_by_day_for_user,
    latest_completed_runs_for_user,
    recent_completed_runs_for_project,
    recent_runs_for_user,
    run_status_counts,
    runs_for_project,
    runs_for_user,
)
from findings.selectors.stats import (
    analyzer_counts,
    category_counts,
    daily_severity_counts,
    severity_counts,
    severity_counts_by_run,
    top_files,
)
from findings.services.payloads import SEVERITY_CHOICES
from projects.selectors.projects import project_status_counts

COMPLETED = "completed"
SEVERITY_VALUES = tuple(value for value, _label in SEVERITY_CHOICES)


def _zero_severities() -> dict[str, int]:
    return {value: 0 for value in SEVERITY_VALUES}


def _sum_counts(counts: dict[str, int]) -> int:
    return sum(counts.values())


def _run_payload(run, severity: dict[str, int]) -> dict:
    return {
        "id": run.id,
        "project_id": run.project_id,
        "project_name": run.project.name,
        "status": run.status,
        "findings_count": _sum_counts(severity),
        "severity_counts": severity,
        "files_scanned": run.files_scanned,
        "duration_ms": run.duration_ms,
        "truncated": run.truncated,
        "error": run.error,
        "created_at": run.created_at,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
    }


def _run_comparison_payload(run, severity: dict[str, int]) -> dict:
    return {
        "id": run.id,
        "completed_at": run.completed_at,
        "findings_count": _sum_counts(severity),
        "severity_counts": severity,
        "files_scanned": run.files_scanned,
        "truncated": run.truncated,
    }


def _project_payload(project) -> dict:
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "source_type": project.source_type,
        "import_status": project.import_status,
        "files_count": project.files_count,
        "skipped_files_count": project.skipped_files_count,
        "created_at": project.created_at,
        "updated_at": project.updated_at,
    }


def _delta_payload(latest, latest_severity, previous, previous_severity) -> dict:
    severity_delta = {
        value: latest_severity[value] - previous_severity[value]
        for value, _label in SEVERITY_CHOICES
    }
    return {
        "basis": "latest_vs_previous_completed",
        "findings": _sum_counts(severity_delta),
        "severity": severity_delta,
        "comparable": (
            latest.files_scanned == previous.files_scanned
            and not latest.truncated
            and not previous.truncated
        ),
        "note": (
            "Écart entre les deux dernières analyses terminées ; "
            "le code source peut avoir changé entre les deux."
        ),
    }


def _trend_payload(user, *, days: int) -> dict:
    since = timezone.now() - timedelta(days=days)
    runs_by_day = {
        row["day"]: row["runs"] for row in completed_runs_by_day_for_user(user, since=since)
    }
    findings_by_day = daily_severity_counts(user=user, since=since)
    days_with_activity = sorted(set(runs_by_day) | set(findings_by_day))
    points = []
    for day in days_with_activity:
        severity = findings_by_day.get(day) or _zero_severities()
        points.append(
            {
                "date": day,
                "completed_runs": runs_by_day.get(day, 0),
                "findings_observed": _sum_counts(severity),
                "severity_counts": severity,
            }
        )
    return {
        "days": days,
        "scope": "history",
        "points": points,
    }


def dashboard_overview(user, *, recent_limit: int = 10, trend_days: int = 30) -> dict:
    projects = project_status_counts(user)
    latest_runs = list(latest_completed_runs_for_user(user))
    latest_ids = [run.id for run in latest_runs]
    current_severity = severity_counts(run_ids=latest_ids)
    current_categories = category_counts(run_ids=latest_ids)
    current_analyzers = analyzer_counts(run_ids=latest_ids)

    user_runs = runs_for_user(user)
    status = run_status_counts(user_runs)
    completed_totals = completed_run_totals(user_runs.filter(status=COMPLETED))
    history_severity = severity_counts(user=user, completed_only=True)

    recent = recent_runs_for_user(user, limit=recent_limit)
    recent_severity = severity_counts_by_run([run.id for run in recent])

    analyzed_projects = len(latest_runs)
    return {
        "generated_at": timezone.now(),
        "projects": {
            **projects,
            "analyzed": analyzed_projects,
            "unanalyzed": max(projects["total"] - analyzed_projects, 0),
        },
        "current": {
            "scope": "latest_completed_run_per_project",
            "analyzed_projects": analyzed_projects,
            "findings_total": _sum_counts(current_severity),
            "severity_counts": current_severity,
            "category_counts": current_categories,
            "analyzer_counts": current_analyzers,
            "files_scanned": sum(run.files_scanned for run in latest_runs),
            "last_completed_at": max(
                (run.completed_at for run in latest_runs if run.completed_at),
                default=None,
            ),
        },
        "history": {
            "scope": "all_completed_runs",
            **status,
            "findings_observed": _sum_counts(history_severity),
            "severity_counts": history_severity,
            "files_scanned": completed_totals["files_scanned"] or 0,
            "first_completed_at": completed_totals["first_completed_at"],
            "last_completed_at": completed_totals["last_completed_at"],
        },
        "recent_runs": [_run_payload(run, recent_severity[run.id]) for run in recent],
        "trend": _trend_payload(user, days=trend_days),
        "notes": {
            "current": (
                "Dernière analyse terminée de chaque projet ; "
                "les comptes proviennent des findings réellement stockés."
            ),
            "history": (
                "Toutes les analyses terminées ; un finding récurrent est "
                "compté à chaque exécution (observations cumulées non dédupliquées)."
            ),
            "trend": (
                "Agrégation quotidienne des analyses terminées, " "sans déduplication des findings."
            ),
        },
    }


def project_dashboard(project, *, timeline_limit: int = 20) -> dict:
    active_run = active_run_for_project(project)

    all_runs = runs_for_project(project)
    status = run_status_counts(all_runs)
    completed_runs = all_runs.filter(status=COMPLETED)
    completed_totals = completed_run_totals(completed_runs)
    history_severity = severity_counts(project=project, completed_only=True)

    # Fetch at least two runs so latest/previous comparison does not depend
    # on how many timeline entries the caller requested.
    completed = recent_completed_runs_for_project(project, limit=max(timeline_limit, 2))
    timeline = completed[:timeline_limit]
    timeline_severity = severity_counts_by_run([run.id for run in completed])
    timeline_payload = [_run_payload(run, timeline_severity[run.id]) for run in timeline]

    latest = completed[0] if completed else None
    previous = completed[1] if len(completed) > 1 else None
    latest_severity = timeline_severity[latest.id] if latest else None
    previous_severity = timeline_severity[previous.id] if previous else None

    latest_payload = None
    if latest is not None and latest_severity is not None:
        latest_payload = _run_payload(latest, latest_severity)
        latest_payload["category_counts"] = category_counts(run_ids=[latest.id])
        latest_payload["analyzer_counts"] = analyzer_counts(run_ids=[latest.id])
        latest_payload["top_files"] = top_files(run_ids=[latest.id], limit=5)

    return {
        "generated_at": timezone.now(),
        "project": _project_payload(project),
        "active_run": (
            _run_payload(active_run, severity_counts(run_ids=[active_run.id]))
            if active_run is not None
            else None
        ),
        "latest_completed_run": latest_payload,
        "previous_completed_run": (
            _run_comparison_payload(previous, previous_severity)
            if previous is not None and previous_severity is not None
            else None
        ),
        "delta": (
            _delta_payload(
                latest,
                latest_severity,
                previous,
                previous_severity,
            )
            if latest is not None
            and previous is not None
            and latest_severity is not None
            and previous_severity is not None
            else None
        ),
        "history": {
            "scope": "all_completed_runs",
            **status,
            "findings_observed": _sum_counts(history_severity),
            "severity_counts": history_severity,
            "files_scanned": completed_totals["files_scanned"] or 0,
            "first_completed_at": completed_totals["first_completed_at"],
            "last_completed_at": completed_totals["last_completed_at"],
            "timeline": timeline_payload,
        },
        "notes": {
            "current": (
                "Dernière analyse terminée du projet ; "
                "les comptes proviennent des findings réellement stockés."
            ),
            "history": (
                "Toutes les analyses terminées du projet ; les findings "
                "récurrents sont comptés à chaque exécution."
            ),
            "delta": (
                "Le delta compare les deux dernières analyses terminées ; "
                "il ne prouve pas une amélioration si le code a changé."
            ),
        },
    }


def history_summary(queryset) -> dict:
    status = run_status_counts(queryset)
    completed_runs = queryset.filter(status=COMPLETED)
    completed_totals = completed_run_totals(completed_runs)
    severity = severity_counts(run_ids=completed_runs.values("id"))
    return {
        **status,
        "findings_observed": _sum_counts(severity),
        "severity_counts": severity,
        "files_scanned": completed_totals["files_scanned"] or 0,
        "first_completed_at": completed_totals["first_completed_at"],
        "last_completed_at": completed_totals["last_completed_at"],
    }
