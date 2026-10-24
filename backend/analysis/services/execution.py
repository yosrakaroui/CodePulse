from __future__ import annotations

import logging
import time

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from analysis.models import AnalysisRun
from analysis.services.runner import AnalysisResult, run_analysis, severity_counts
from analysis.services.sonarqube import (
    ANALYZER_NAME,
    import_sonarqube_issues,
    sonarqube_settings,
)
from findings.services.ingest import store_findings
from findings.services.payloads import SEVERITY_CHOICES
from projects.selectors.sonarqube import project_sonarqube_key
from projects.services.sources import ProjectSource, load_project_sources

logger = logging.getLogger("codepulse.analysis")

INTERNAL_ERROR = "L'analyse a échoué pour une raison interne."
NO_FILES_ERROR = "Le projet ne contient aucun fichier à analyser."
NO_ANALYZER_ERROR = "Aucune analyse n'a pu être exécutée."


def _empty_severity_counts() -> dict[str, int]:
    return {value: 0 for value, _label in SEVERITY_CHOICES}


def _merge_sonarqube_import(
    result: AnalysisResult,
    *,
    project_id,
    sources: list[ProjectSource],
) -> None:
    if not sonarqube_settings().enabled:
        return

    remaining = max(0, settings.ANALYSIS_MAX_FINDINGS - len(result.findings))
    imported = import_sonarqube_issues(
        project_key=project_sonarqube_key(project_id),
        sources=sources,
        remaining=remaining,
    )
    if imported is None:
        return

    max_warnings = max(0, settings.ANALYSIS_MAX_WARNINGS)
    warnings_added = 0
    warnings_dropped = 0
    for warning in imported.warnings:
        if len(result.warnings) >= max_warnings:
            warnings_dropped += 1
            continue
        result.warnings.append(warning)
        warnings_added += 1
    if warnings_dropped:
        result.truncated = True

    remaining_findings = max(0, settings.ANALYSIS_MAX_FINDINGS - len(result.findings))
    accepted = imported.findings[:remaining_findings]
    if len(accepted) < len(imported.findings):
        result.truncated = True
    result.findings.extend(accepted)
    result.truncated = result.truncated or imported.truncated
    result.severity_counts = severity_counts(result.findings)
    result.duration_ms += imported.duration_ms

    status_payload = {
        "status": imported.status,
        "findings": len(accepted),
        "files_scanned": 0,
        "warnings": warnings_added,
        "truncated": imported.truncated or warnings_dropped > 0,
        "duration_ms": imported.duration_ms,
    }
    if imported.reason:
        status_payload["reason"] = imported.reason
    if imported.status == "failed":
        status_payload["error"] = "L'import SonarQube a échoué."
    result.analyzer_status[ANALYZER_NAME] = status_payload
    if imported.status == "completed":
        result.all_failed = False


def execute_analysis_run(run_id) -> str:
    claimed = AnalysisRun.objects.filter(
        id=run_id,
        status=AnalysisRun.Status.PENDING,
    ).update(
        status=AnalysisRun.Status.RUNNING,
        started_at=timezone.now(),
        completed_at=None,
        duration_ms=None,
        error="",
    )
    if not claimed:
        return "ignored"

    run = AnalysisRun.objects.filter(id=run_id).only("id", "project_id").first()
    if run is None:
        return "ignored"

    started = time.monotonic()
    try:
        sources = load_project_sources(run.project_id)
        if not sources:
            AnalysisRun.objects.filter(id=run.id).update(
                status=AnalysisRun.Status.FAILED,
                error=NO_FILES_ERROR,
                severity_counts=_empty_severity_counts(),
                analyzer_status={},
                warnings=[],
                files_scanned=0,
                findings_count=0,
                completed_at=timezone.now(),
                duration_ms=int((time.monotonic() - started) * 1000),
            )
            return "failed"

        result = run_analysis(sources)
        _merge_sonarqube_import(result, project_id=run.project_id, sources=sources)
        elapsed_ms = int((time.monotonic() - started) * 1000)
        if result.all_failed:
            AnalysisRun.objects.filter(id=run.id).update(
                status=AnalysisRun.Status.FAILED,
                error=NO_ANALYZER_ERROR,
                analyzer_status=result.analyzer_status,
                warnings=result.warnings,
                severity_counts=result.severity_counts,
                files_scanned=result.files_scanned,
                findings_count=0,
                truncated=result.truncated,
                completed_at=timezone.now(),
                duration_ms=elapsed_ms,
            )
            return "failed"

        with transaction.atomic():
            findings_count, severity_counts = store_findings(
                analysis_run_id=run.id,
                project_id=run.project_id,
                payloads=result.findings,
                evidence_max_chars=settings.ANALYSIS_EVIDENCE_MAX_CHARS,
            )
            AnalysisRun.objects.filter(id=run.id).update(
                status=AnalysisRun.Status.COMPLETED,
                error="",
                analyzer_status=result.analyzer_status,
                warnings=result.warnings,
                severity_counts=severity_counts,
                files_scanned=result.files_scanned,
                findings_count=findings_count,
                truncated=result.truncated,
                completed_at=timezone.now(),
                duration_ms=elapsed_ms,
            )
    except Exception as exc:
        logger.error("Exécution d'analyse en échec (%s)", type(exc).__name__)
        AnalysisRun.objects.filter(id=run.id).update(
            status=AnalysisRun.Status.FAILED,
            error=INTERNAL_ERROR,
            severity_counts=_empty_severity_counts(),
            findings_count=0,
            completed_at=timezone.now(),
            duration_ms=int((time.monotonic() - started) * 1000),
        )
        return "failed"

    return "completed"
