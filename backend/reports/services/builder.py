from __future__ import annotations

from collections import Counter

from django.conf import settings
from django.utils import timezone

from analysis.services.registry import spec_by_name
from analysis.services.sonarqube import SONAR_LIMITATIONS
from findings.selectors.findings import findings_for_project
from findings.services.payloads import (
    CATEGORY_CHOICES,
    CONFIDENCE_CHOICES,
    SEVERITY_CHOICES,
)

REPORT_SCHEMA_VERSION = "1.0"
REPORT_SCOPE = "stored_findings_of_one_analysis"
MAX_TOP_FILES = 10
MAX_LIMITATIONS = 40

ANALYSIS_STATUS_LABELS = {
    "pending": "En attente",
    "running": "En cours",
    "completed": "Terminée",
    "failed": "Échouée",
}
SKIP_REASON_LABELS = {
    "no_compatible_files": "aucun fichier compatible",
    "limit_reached": "limite globale de findings atteinte",
}
DISCLAIMER = (
    "Les findings sont des motifs heuristiques à vérifier, pas des vulnérabilités "
    "confirmées. Une absence de finding ne garantit pas l'absence de vulnérabilité."
)
BASE_LIMITATIONS = (
    "L'analyse est statique : aucun code du projet n'est exécuté.",
    "Chaque finding est un signal heuristique à vérifier manuellement dans son contexte.",
    (
        "Les analyseurs internes couvrent principalement Python et JavaScript/TypeScript ; "
        "les autres langages ne bénéficient pas des mêmes heuristiques."
    ),
    (
        "Les fichiers exclus à l'import, non textuels, trop volumineux ou au-delà des "
        "limites du projet ne sont pas couverts."
    ),
    "Les extraits de secrets sont masqués ; les valeurs détectées ne sont pas conservées.",
    (
        "Ce rapport ne remplace pas une revue de code, un test d'intrusion ou un scan "
        "de sécurité dédié."
    ),
    (
        "Le rapport est généré à la demande depuis les findings stockés ; il ne relance "
        "aucune analyse."
    ),
)

SEVERITY_LABELS = dict(SEVERITY_CHOICES)
CATEGORY_LABELS = dict(CATEGORY_CHOICES)
CONFIDENCE_LABELS = dict(CONFIDENCE_CHOICES)
SEVERITY_VALUES = tuple(SEVERITY_LABELS)
CATEGORY_VALUES = tuple(CATEGORY_LABELS)


def _counts(findings, attribute: str, values: tuple[str, ...]) -> dict[str, int]:
    counts = {value: 0 for value in values}
    for finding in findings:
        value = getattr(finding, attribute, "")
        if value in counts:
            counts[value] += 1
    return counts


def _breakdown(counts: dict[str, int], labels: dict[str, str]) -> list[dict]:
    return [
        {"value": value, "label": labels.get(value, value), "count": count}
        for value, count in counts.items()
    ]


def _analyzer_counts(findings) -> dict[str, int]:
    counts = Counter(finding.analyzer for finding in findings)
    return dict(sorted(counts.items(), key=lambda item: (-item[1], item[0])))


def _top_files(findings, *, limit: int = MAX_TOP_FILES) -> list[dict]:
    counts = Counter(finding.file_path for finding in findings)
    ordered = sorted(counts.items(), key=lambda item: (-item[1], item[0]))
    return [{"file_path": path, "count": count} for path, count in ordered[:limit]]


def _finding_payload(finding) -> dict:
    return {
        "id": finding.id,
        "analyzer": finding.analyzer,
        "rule_id": finding.rule_id,
        "category": finding.category,
        "category_label": CATEGORY_LABELS.get(finding.category, finding.category),
        "severity": finding.severity,
        "severity_label": SEVERITY_LABELS.get(finding.severity, finding.severity),
        "confidence": finding.confidence,
        "confidence_label": CONFIDENCE_LABELS.get(
            finding.confidence,
            finding.confidence,
        ),
        "title": finding.title,
        "message": finding.message,
        "remediation": finding.remediation,
        "file_path": finding.file_path,
        "line_start": finding.line_start,
        "line_end": finding.line_end,
        "column_start": finding.column_start,
        "evidence": finding.evidence,
        "metadata": finding.metadata if isinstance(finding.metadata, dict) else {},
    }


def _project_payload(run) -> dict:
    project = run.project
    return {
        "id": project.id,
        "name": project.name,
        "description": project.description,
        "source_type": project.source_type,
        "files_count": project.files_count,
        "import_status": project.import_status,
        "created_at": project.created_at,
    }


def _analysis_payload(run) -> dict:
    return {
        "id": run.id,
        "status": run.status,
        "status_label": ANALYSIS_STATUS_LABELS.get(run.status, run.status),
        "created_at": run.created_at,
        "started_at": run.started_at,
        "completed_at": run.completed_at,
        "duration_ms": run.duration_ms,
        "files_scanned": run.files_scanned,
        "truncated": run.truncated,
        "error": run.error,
        "warnings": run.warnings if isinstance(run.warnings, list) else [],
        "analyzer_status": (run.analyzer_status if isinstance(run.analyzer_status, dict) else {}),
    }


def _analyzer_label(name: str) -> str:
    if name == "sonarqube":
        return "SonarQube"
    spec = spec_by_name(name)
    return spec.label if spec is not None else name


def _limitation_items(run, *, findings_count: int) -> list[str]:
    items = list(BASE_LIMITATIONS)
    items.append(
        "L'analyse est bornée à "
        f"{settings.ANALYSIS_MAX_FINDINGS} findings, "
        f"{settings.ANALYSIS_MAX_FINDINGS_PER_FILE} par fichier et "
        f"{settings.ANALYSIS_MAX_WARNINGS} avertissements."
    )

    if run.truncated:
        items.append(
            "L'analyse a atteint une limite de résultats : des findings ou des "
            "avertissements peuvent manquer."
        )
    if findings_count == 0:
        items.append(
            "Aucun finding n'a été enregistré pour cette analyse ; cela ne garantit "
            "pas l'absence de problème."
        )
    if not run.files_scanned:
        items.append(
            "Aucun fichier n'a été comptabilisé comme analysé ; le rapport peut être vide "
            "ou incomplet."
        )

    warnings = run.warnings if isinstance(run.warnings, list) else []
    if warnings:
        items.append(
            f"L'analyse a produit {len(warnings)} avertissement(s) ; ils ne sont pas "
            "tous détaillés dans ce rapport."
        )

    statuses = run.analyzer_status if isinstance(run.analyzer_status, dict) else {}
    if not statuses:
        items.append("Aucun analyseur n'a laissé de statut détaillé dans cette analyse.")
    for name, payload in statuses.items():
        if not isinstance(payload, dict):
            continue
        label = _analyzer_label(name)
        state = payload.get("status")
        if state == "failed":
            items.append(
                f"L'analyseur {label} a échoué ; ses résultats sont absents de ce rapport."
            )
        elif state == "skipped":
            reason = SKIP_REASON_LABELS.get(
                str(payload.get("reason", "")),
                "raison non détaillée",
            )
            items.append(f"L'analyseur {label} a été ignoré ({reason}).")
        if payload.get("truncated"):
            items.append(
                f"L'analyseur {label} a tronqué ses résultats ; des findings peuvent manquer."
            )

        spec = spec_by_name(name)
        if spec is not None:
            items.extend(f"{label} : {limitation}" for limitation in spec.limitations)
        elif name == "sonarqube":
            items.extend(f"SonarQube : {limitation}" for limitation in SONAR_LIMITATIONS)

    deduplicated = []
    seen = set()
    for item in items:
        cleaned = " ".join(str(item).split())
        if not cleaned or cleaned in seen:
            continue
        seen.add(cleaned)
        deduplicated.append(cleaned)
        if len(deduplicated) >= MAX_LIMITATIONS:
            break
    return deduplicated


def build_report(run) -> dict:
    findings = list(findings_for_project(run.project, analysis_run=run))
    severity_counts = _counts(findings, "severity", SEVERITY_VALUES)
    category_counts = _counts(findings, "category", CATEGORY_VALUES)
    analyzer_counts = _analyzer_counts(findings)
    files_with_findings = len({finding.file_path for finding in findings})

    summary = {
        "findings_total": len(findings),
        "files_with_findings": files_with_findings,
        "severity_counts": severity_counts,
        "severity_breakdown": _breakdown(severity_counts, SEVERITY_LABELS),
        "category_counts": category_counts,
        "category_breakdown": _breakdown(category_counts, CATEGORY_LABELS),
        "analyzer_counts": analyzer_counts,
        "top_files": _top_files(findings),
    }

    return {
        "schema_version": REPORT_SCHEMA_VERSION,
        "generated_at": timezone.now(),
        "project": _project_payload(run),
        "analysis": _analysis_payload(run),
        "summary": summary,
        "findings": [_finding_payload(finding) for finding in findings],
        "limitations": {
            "items": _limitation_items(run, findings_count=len(findings)),
            "disclaimer": DISCLAIMER,
            "scope": REPORT_SCOPE,
            "generated_on_demand": True,
            "analysis_limits": {
                "max_findings": settings.ANALYSIS_MAX_FINDINGS,
                "max_findings_per_file": settings.ANALYSIS_MAX_FINDINGS_PER_FILE,
                "max_warnings": settings.ANALYSIS_MAX_WARNINGS,
                "max_evidence_chars": settings.ANALYSIS_EVIDENCE_MAX_CHARS,
            },
        },
    }
