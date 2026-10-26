from __future__ import annotations

import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass, field

from django.conf import settings

from analysis.services.analyzers.base import make_warning
from analysis.services.registry import AnalyzerSpec, enabled_specs
from findings.services.payloads import (
    SEVERITY_CHOICES,
    FindingPayload,
)
from projects.services.sources import ProjectSource

logger = logging.getLogger("codepulse.analysis")


@dataclass
class AnalysisResult:
    findings: list[FindingPayload] = field(default_factory=list)
    analyzer_status: dict[str, dict] = field(default_factory=dict)
    warnings: list[dict] = field(default_factory=list)
    severity_counts: dict[str, int] = field(default_factory=dict)
    files_scanned: int = 0
    truncated: bool = False
    all_failed: bool = True
    duration_ms: int = 0
    scanned_paths: set[str] = field(default_factory=set, repr=False)


def severity_counts(findings: Sequence[FindingPayload]) -> dict[str, int]:
    counts = {value: 0 for value, _label in SEVERITY_CHOICES}
    for finding in findings:
        if finding.severity in counts:
            counts[finding.severity] += 1
    return counts


def run_analysis(
    files: Sequence[ProjectSource],
    *,
    specs: Sequence[AnalyzerSpec] | None = None,
) -> AnalysisResult:
    started = time.monotonic()
    specs = list(specs) if specs is not None else enabled_specs()
    max_findings = max(0, settings.ANALYSIS_MAX_FINDINGS)
    max_warnings = max(0, settings.ANALYSIS_MAX_WARNINGS)

    result = AnalysisResult()
    result.severity_counts = {value: 0 for value, _label in SEVERITY_CHOICES}
    scanned_paths: set[str] = set()

    def add_warning(warning: dict) -> bool:
        if len(result.warnings) >= max_warnings:
            result.truncated = True
            return False
        result.warnings.append(warning)
        return True

    if not specs:
        result.analyzer_status = {}
        result.all_failed = True
        result.duration_ms = int((time.monotonic() - started) * 1000)
        return result

    for spec in specs:
        remaining = max_findings - len(result.findings)
        if remaining <= 0:
            result.truncated = True
            result.analyzer_status[spec.name] = {
                "status": "skipped",
                "reason": "limit_reached",
                "findings": 0,
                "files_scanned": 0,
                "warnings": 0,
                "truncated": False,
                "duration_ms": 0,
            }
            continue

        applicable = (
            list(files)
            if spec.languages is None
            else [source for source in files if source.language in spec.languages]
        )
        if not applicable:
            result.analyzer_status[spec.name] = {
                "status": "skipped",
                "reason": "no_compatible_files",
                "findings": 0,
                "files_scanned": 0,
                "warnings": 0,
                "truncated": False,
                "duration_ms": 0,
            }
            continue

        analyzer_started = time.monotonic()
        try:
            output = spec.build().analyze(applicable, max_findings=remaining)
        except Exception as exc:
            logger.error("Analyseur %s en échec (%s)", spec.name, type(exc).__name__)
            add_warning(
                make_warning(
                    spec.name,
                    "analyzer_failed",
                    "L'analyseur a échoué pour une raison interne ; "
                    "les autres analyses ont continué.",
                )
            )
            result.analyzer_status[spec.name] = {
                "status": "failed",
                "error": "L'analyseur a échoué pour une raison interne.",
                "findings": 0,
                "files_scanned": 0,
                "warnings": 0,
                "truncated": False,
                "duration_ms": int((time.monotonic() - analyzer_started) * 1000),
            }
            continue

        analyzer_warnings = 0
        for warning in output.warnings:
            if add_warning(warning):
                analyzer_warnings += 1

        accepted = output.findings[:remaining]
        if len(output.findings) > len(accepted):
            output.truncated = True
        if output.truncated:
            result.truncated = True
            if add_warning(
                make_warning(
                    spec.name,
                    "findings_truncated",
                    "La limite de findings a été atteinte ; certains résultats peuvent manquer.",
                )
            ):
                analyzer_warnings += 1

        result.findings.extend(accepted)
        scanned_paths.update(output.scanned_paths)
        result.scanned_paths.update(output.scanned_paths)
        result.analyzer_status[spec.name] = {
            "status": "completed",
            "findings": len(accepted),
            "files_scanned": output.files_scanned,
            "warnings": analyzer_warnings,
            "truncated": output.truncated,
            "duration_ms": int((time.monotonic() - analyzer_started) * 1000),
        }

    result.files_scanned = len(scanned_paths)
    result.severity_counts = severity_counts(result.findings)
    result.all_failed = not any(
        status.get("status") == "completed" for status in result.analyzer_status.values()
    )
    result.duration_ms = int((time.monotonic() - started) * 1000)
    return result
