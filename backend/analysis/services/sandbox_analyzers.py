from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from django.conf import settings

from analysis.services.analyzers.base import (
    FindingCollector,
    bounded_text,
    evidence_from_line,
    make_warning,
)
from analysis.services.runner import AnalysisResult, severity_counts
from common.masking import mask_secrets
from findings.services.payloads import CATEGORIES, CONFIDENCES, FindingPayload
from projects.services.sources import ProjectSource
from testing.services.exceptions import (
    SandboxUnavailable,
    SourcePackagingError,
    UnsupportedFramework,
)
from testing.services.frameworks import IMAGE_NAME_RE
from testing.services.packaging import (
    SourceArchive,
    build_archive_from_sources,
    is_analyzer_config,
)
from testing.services.sandbox import (
    SandboxStatus,
    run_sandbox_command,
    sandbox_image_status,
)
from testing.services.worker_status import worker_sandbox_image_status

logger = logging.getLogger("codepulse.analysis")

TRUNCATION_MARKER = "[codepulse:output-truncated"
SEMGREP_CONFIG_PATH = "/opt/codepulse/semgrep/rules.yml"
ESLINT_CONFIG_PATH = "/opt/codepulse/eslint/eslint.config.mjs"
MAX_TOOL_FINDINGS = 5000
SEMGREP_SEVERITY_MAP = {"ERROR": "high", "WARNING": "medium", "INFO": "low"}
ESLINT_SECURITY_RULES = {
    "no-eval",
    "no-implied-eval",
    "no-new-func",
    "no-script-url",
    "no-unsafe-negation",
}
ESLINT_RELIABILITY_RULES = {
    "no-unreachable",
    "no-dupe-keys",
    "no-func-assign",
    "no-import-assign",
    "no-obj-calls",
    "no-sparse-arrays",
    "no-unexpected-multiline",
    "use-isnan",
    "valid-typeof",
    "no-prototype-builtins",
    "no-unsafe-finally",
}


@dataclass(frozen=True, slots=True)
class ExternalAnalyzerSpec:
    name: str
    label: str
    description: str
    image_setting: str
    enabled_setting: str
    timeout_setting: str
    languages: frozenset[str] | None
    limitations: tuple[str, ...]
    executes_project_code: bool = False
    command: tuple[str, ...] = field(default_factory=tuple)

    @property
    def image(self) -> str:
        value = getattr(settings, self.image_setting, "")
        if not isinstance(value, str) or not IMAGE_NAME_RE.fullmatch(value):
            raise UnsupportedFramework(
                "L'image de l'analyseur configurée est invalide.",
                code="sandbox_misconfigured",
            )
        return value

    @property
    def enabled(self) -> bool:
        return bool(getattr(settings, self.enabled_setting, False))

    @property
    def timeout_seconds(self) -> int:
        try:
            value = int(getattr(settings, self.timeout_setting, 120))
        except (TypeError, ValueError):
            return 120
        return max(1, min(900, value))

    def build_command(self) -> tuple[str, ...]:
        return self.command


SEMGREP_SPEC = ExternalAnalyzerSpec(
    name="semgrep",
    label="Semgrep (sandbox)",
    description=(
        "Analyse sémantique par un ruleset applicatif embarqué, exécutée dans la "
        "sandbox Docker avec le réseau désactivé."
    ),
    image_setting="SANDBOX_SEMGREP_IMAGE",
    enabled_setting="SEMGREP_ENABLED",
    timeout_setting="SEMGREP_TIMEOUT_SECONDS",
    languages=frozenset({"python", "javascript"}),
    limitations=(
        "Seules les règles fournies par CodePulseAI sont utilisées ; aucune règle "
        "distante ou du dépôt n'est chargée.",
        "Les fichiers de configuration Semgrep du projet sont retirés de l'archive.",
        "Les commentaires nosemgrep du projet sont ignorés.",
        "L'analyse ne couvre que Python et JavaScript avec le ruleset applicatif.",
    ),
    executes_project_code=False,
    command=(
        "semgrep",
        "scan",
        "--config",
        SEMGREP_CONFIG_PATH,
        "--json",
        "--quiet",
        "--no-rewrite-rule-ids",
        "--metrics=off",
        "--disable-version-check",
        "--disable-nosem",
        "--no-git-ignore",
        "--jobs",
        "1",
        "--max-target-bytes",
        str(max(1024, settings.MAX_PROJECT_FILE_BYTES)),
        "/workspace",
    ),
)

ESLINT_SPEC = ExternalAnalyzerSpec(
    name="eslint",
    label="ESLint (sandbox)",
    description=(
        "Analyse JavaScript par une configuration plate applicative, exécutée dans "
        "la sandbox Docker avec le réseau désactivé."
    ),
    image_setting="SANDBOX_ESLINT_IMAGE",
    enabled_setting="ESLINT_ENABLED",
    timeout_setting="ESLINT_TIMEOUT_SECONDS",
    languages=frozenset({"javascript"}),
    limitations=(
        "Seule la configuration et les règles fournies par CodePulseAI sont chargées.",
        "Les configurations ESLint, .eslintrc*, package.json et node_modules du projet "
        "sont ignorés.",
        "Le JavaScript est analysé syntaxiquement ; le code du projet n'est pas exécuté.",
        "Les fichiers TypeScript ne sont pas couverts par cet analyseur.",
    ),
    executes_project_code=False,
    command=(
        "eslint",
        "--no-config-lookup",
        "--config",
        ESLINT_CONFIG_PATH,
        "--format",
        "json",
        "--no-color",
        "--no-warn-ignored",
        "/workspace",
    ),
)

EXTERNAL_ANALYZER_SPECS = (SEMGREP_SPEC, ESLINT_SPEC)
_SPECS_BY_NAME = {spec.name: spec for spec in EXTERNAL_ANALYZER_SPECS}


def external_spec_by_name(name: str) -> ExternalAnalyzerSpec | None:
    return _SPECS_BY_NAME.get(name)


def enabled_external_specs() -> list[ExternalAnalyzerSpec]:
    return [spec for spec in EXTERNAL_ANALYZER_SPECS if spec.enabled]


@dataclass
class SandboxAnalyzerResult:
    status: str
    reason: str = ""
    findings: list[FindingPayload] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    scanned_paths: list[str] = field(default_factory=list)
    truncated: bool = False
    findings_truncated: bool = False
    duration_ms: int = 0
    exit_code: int | None = None
    timed_out: bool = False


def _positive_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def _relative_path(raw: object, sources_by_path: dict[str, ProjectSource]) -> str | None:
    if not isinstance(raw, str) or not raw:
        return None
    normalized = raw.replace("\\", "/")
    if normalized.startswith("/workspace/"):
        normalized = normalized[len("/workspace/") :]
    if normalized.startswith("/") or normalized.startswith("~"):
        return None
    path = PurePosixPath(normalized)
    if not path.parts or any(part in ("", ".", "..") for part in path.parts):
        return None
    candidate = str(path)
    if candidate not in sources_by_path:
        return None
    if is_analyzer_config(candidate):
        return None
    return candidate


def _bounded_message(value: object, limit: int = 1000) -> str:
    return mask_secrets("" if value is None else str(value)).strip()[:limit]


def _strip_truncation_marker(output: str) -> tuple[str, bool]:
    index = output.find(TRUNCATION_MARKER)
    if index < 0:
        return output, False
    return output[:index].rstrip(), True


def _decode_json(output: str) -> tuple[Any | None, str]:
    body, _truncated = _strip_truncation_marker(output)
    try:
        return json.loads(body), ""
    except (TypeError, json.JSONDecodeError):
        return None, "invalid_json"


def _semgrep_findings(
    payload: dict[str, Any],
    *,
    sources: dict[str, ProjectSource],
    line_cache: dict[str, list[str]],
    remaining: int,
) -> tuple[list[FindingPayload], list[dict], bool]:
    results = payload.get("results")
    if not isinstance(results, list):
        return [], [], False

    collector = FindingCollector(
        analyzer=SEMGREP_SPEC.name,
        max_findings=max(0, min(remaining, MAX_TOOL_FINDINGS)),
        per_file_max=settings.ANALYSIS_MAX_FINDINGS_PER_FILE,
    )
    warnings: list[dict] = []
    evidence_limit = settings.ANALYSIS_EVIDENCE_MAX_CHARS

    errors = payload.get("errors")
    if isinstance(errors, list) and errors:
        warnings.append(
            make_warning(
                SEMGREP_SPEC.name,
                "tool_errors",
                "Semgrep a signalé des erreurs non bloquantes pendant l'analyse.",
            )
        )

    for raw in results[:MAX_TOOL_FINDINGS]:
        if collector.full:
            collector.truncated = True
            break
        if not isinstance(raw, dict):
            continue
        file_path = _relative_path(raw.get("path"), sources)
        rule_id = raw.get("check_id")
        if file_path is None or not isinstance(rule_id, str) or not rule_id.strip():
            continue

        start = raw.get("start")
        end = raw.get("end")
        line_start = _positive_int(start.get("line")) if isinstance(start, dict) else None
        line_end = _positive_int(end.get("line")) if isinstance(end, dict) else None
        if line_end is not None and line_start is not None and line_end < line_start:
            line_end = line_start

        extra = raw.get("extra")
        if not isinstance(extra, dict):
            extra = {}
        metadata = extra.get("metadata")
        if not isinstance(metadata, dict):
            metadata = {}
        category = str(metadata.get("category") or "security").lower()
        if category not in CATEGORIES:
            category = "security"
        confidence = str(metadata.get("confidence") or "medium").lower()
        if confidence not in CONFIDENCES:
            confidence = "medium"
        severity = SEMGREP_SEVERITY_MAP.get(str(extra.get("severity") or "").upper(), "medium")
        message = _bounded_message(
            extra.get("message") or f"Règle Semgrep {rule_id.strip()} déclenchée."
        )
        if file_path not in line_cache:
            line_cache[file_path] = sources[file_path].content.splitlines()
        evidence = evidence_from_line(line_cache[file_path], line_start, evidence_limit)

        collector.add(
            FindingPayload(
                analyzer=SEMGREP_SPEC.name,
                rule_id=f"SEMGREP-{rule_id.strip()}"[:64],
                category=category,
                severity=severity,
                confidence=confidence,
                title=bounded_text(f"Semgrep : {rule_id.strip()}", 200),
                message=message,
                remediation=_bounded_message(
                    metadata.get("remediation") or "Vérifier et corriger le motif signalé.",
                    1000,
                ),
                file_path=file_path,
                line_start=line_start,
                line_end=line_end,
                evidence=evidence,
                metadata={
                    "source": "semgrep",
                    "rule": bounded_text(rule_id.strip(), 200),
                    "engine": "semgrep",
                },
            )
        )

    return collector.findings, warnings, collector.truncated


def _eslint_findings(
    payload: Any,
    *,
    sources: dict[str, ProjectSource],
    line_cache: dict[str, list[str]],
    remaining: int,
) -> tuple[list[FindingPayload], list[dict], bool]:
    if not isinstance(payload, list):
        return [], [], False

    collector = FindingCollector(
        analyzer=ESLINT_SPEC.name,
        max_findings=max(0, min(remaining, MAX_TOOL_FINDINGS)),
        per_file_max=settings.ANALYSIS_MAX_FINDINGS_PER_FILE,
    )
    warnings: list[dict] = []
    evidence_limit = settings.ANALYSIS_EVIDENCE_MAX_CHARS

    for entry in payload[:MAX_TOOL_FINDINGS]:
        if collector.full:
            collector.truncated = True
            break
        if not isinstance(entry, dict):
            continue
        file_path = _relative_path(entry.get("filePath"), sources)
        if file_path is None:
            continue
        messages = entry.get("messages")
        if not isinstance(messages, list):
            continue
        if file_path not in line_cache:
            line_cache[file_path] = sources[file_path].content.splitlines()

        for raw in messages[:MAX_TOOL_FINDINGS]:
            if collector.full:
                break
            if not isinstance(raw, dict):
                continue
            rule = raw.get("ruleId")
            rule_id = rule.strip() if isinstance(rule, str) and rule.strip() else "fatal"
            message = _bounded_message(raw.get("message") or "Message ESLint.")
            line = _positive_int(raw.get("line"))
            end_line = _positive_int(raw.get("endLine"))
            column = _positive_int(raw.get("column"))
            if end_line is not None and line is not None and end_line < line:
                end_line = line

            if rule_id == "fatal":
                category, severity, confidence = "reliability", "medium", "low"
            elif rule_id in ESLINT_SECURITY_RULES:
                category, severity, confidence = "security", "high", "medium"
            elif rule_id in ESLINT_RELIABILITY_RULES:
                category, severity, confidence = "reliability", "medium", "medium"
            else:
                category, severity, confidence = "quality", "low", "medium"

            collector.add(
                FindingPayload(
                    analyzer=ESLINT_SPEC.name,
                    rule_id=f"ESLINT-{rule_id}"[:64],
                    category=category,
                    severity=severity,
                    confidence=confidence,
                    title=bounded_text(f"ESLint : {rule_id}", 200),
                    message=message,
                    remediation="Corriger le code conformément à la règle ESLint.",
                    file_path=file_path,
                    line_start=line,
                    line_end=end_line,
                    column_start=column,
                    evidence=evidence_from_line(line_cache[file_path], line, evidence_limit),
                    metadata={
                        "source": "eslint",
                        "rule": bounded_text(rule_id, 200),
                        "engine": "eslint",
                    },
                )
            )

    return collector.findings, warnings, collector.truncated


def _unavailable_result(
    spec: ExternalAnalyzerSpec, reason: str, message: str
) -> SandboxAnalyzerResult:
    return SandboxAnalyzerResult(
        status="unavailable",
        reason=reason,
        warnings=[make_warning(spec.name, "analyzer_unavailable", message)],
    )


def run_external_analyzer(
    spec: ExternalAnalyzerSpec,
    *,
    archive: SourceArchive,
    sources: list[ProjectSource],
    run_id: str,
    remaining: int,
) -> SandboxAnalyzerResult:
    try:
        image = spec.image
    except UnsupportedFramework as exc:
        return SandboxAnalyzerResult(
            status="unavailable",
            reason=exc.code,
            warnings=[make_warning(spec.name, "analyzer_unavailable", str(exc))],
        )

    status = sandbox_image_status(image, spec.name)
    if not status.available:
        messages = {
            "sandbox_disabled": "La sandbox Docker est désactivée sur cette instance.",
            "docker_unavailable": "Le moteur Docker de la sandbox est inaccessible.",
            "image_missing": "L'image de sandbox de cet analyseur n'est pas construite.",
            "sandbox_misconfigured": "L'image de sandbox de cet analyseur est mal configurée.",
        }
        return _unavailable_result(
            spec,
            status.reason,
            messages.get(status.reason, "La sandbox de cet analyseur est indisponible."),
        )

    started = time.monotonic()
    try:
        result = run_sandbox_command(
            image=image,
            command=spec.build_command(),
            archive=archive,
            run_id=run_id,
            prefix=f"codepulse-analysis-{spec.name}-",
            network="none",
            env_passthrough=("NO_COLOR", "SEMGREP_SEND_METRICS"),
            env={"NO_COLOR": "1", "SEMGREP_SEND_METRICS": "off"},
            timeout_seconds=spec.timeout_seconds,
            check_status=False,
        )
    except SandboxUnavailable as exc:
        return _unavailable_result(spec, exc.code, str(exc))
    except Exception:
        logger.error("Analyseur sandbox %s en échec interne", spec.name)
        return SandboxAnalyzerResult(
            status="failed",
            reason="internal_error",
            warnings=[
                make_warning(
                    spec.name,
                    "analyzer_failed",
                    "L'analyseur sandbox a échoué pour une raison interne.",
                )
            ],
            duration_ms=int((time.monotonic() - started) * 1000),
        )

    duration_ms = result.duration_ms
    if result.timed_out:
        return SandboxAnalyzerResult(
            status="failed",
            reason="analyzer_timeout",
            warnings=[
                make_warning(
                    spec.name,
                    "analyzer_timeout",
                    "L'analyseur sandbox a dépassé le délai maximal et a été arrêté.",
                )
            ],
            duration_ms=duration_ms,
            exit_code=result.exit_code,
            timed_out=True,
        )
    if result.docker_error:
        return SandboxAnalyzerResult(
            status="failed",
            reason="sandbox_unavailable",
            warnings=[
                make_warning(
                    spec.name,
                    "sandbox_unavailable",
                    "Le moteur Docker de la sandbox a refusé l'exécution.",
                )
            ],
            duration_ms=duration_ms,
            exit_code=result.exit_code,
        )

    output, truncated = _strip_truncation_marker(result.output)
    payload, parse_error = _decode_json(output)
    if parse_error or payload is None:
        return SandboxAnalyzerResult(
            status="failed",
            reason="output_truncated" if truncated else "invalid_output",
            warnings=[
                make_warning(
                    spec.name,
                    "output_truncated" if truncated else "invalid_output",
                    (
                        "La sortie de l'analyseur sandbox a été tronquée avant la fin du JSON."
                        if truncated
                        else "La sortie JSON de l'analyseur sandbox est absente ou invalide."
                    ),
                )
            ],
            truncated=truncated,
            duration_ms=duration_ms,
            exit_code=result.exit_code,
        )

    sources_by_path = {source.path: source for source in sources}
    line_cache: dict[str, list[str]] = {}
    if spec.name == SEMGREP_SPEC.name:
        findings, warnings, collector_truncated = _semgrep_findings(
            payload,
            sources=sources_by_path,
            line_cache=line_cache,
            remaining=remaining,
        )
    else:
        findings, warnings, collector_truncated = _eslint_findings(
            payload,
            sources=sources_by_path,
            line_cache=line_cache,
            remaining=remaining,
        )

    if truncated:
        warnings.append(
            make_warning(
                spec.name,
                "output_truncated",
                "La sortie de l'analyseur sandbox a été tronquée par la limite de taille.",
            )
        )
    if result.exit_code not in (0, 1):
        warnings.append(
            make_warning(
                spec.name,
                "tool_exit_code",
                "L'analyseur sandbox a terminé avec un code de sortie non nul.",
            )
        )
    if not result.cleaned:
        warnings.append(
            make_warning(
                spec.name,
                "cleanup_failed",
                "Le conteneur de l'analyseur n'a pas pu être supprimé automatiquement.",
            )
        )

    if not findings and result.exit_code not in (0, 1) and not warnings:
        return SandboxAnalyzerResult(
            status="failed",
            reason="analyzer_failed",
            warnings=[
                make_warning(
                    spec.name,
                    "analyzer_failed",
                    "L'analyseur sandbox n'a produit aucun résultat exploitable.",
                )
            ],
            truncated=truncated,
            duration_ms=duration_ms,
            exit_code=result.exit_code,
        )

    scanned_paths = [
        source.path
        for source in sources
        if spec.languages is None or source.language in spec.languages
    ]
    return SandboxAnalyzerResult(
        status="completed",
        findings=findings,
        warnings=warnings,
        scanned_paths=scanned_paths,
        truncated=truncated or collector_truncated,
        findings_truncated=collector_truncated,
        duration_ms=duration_ms,
        exit_code=result.exit_code,
    )


def _add_warnings(result: AnalysisResult, warnings: list[dict]) -> int:
    max_warnings = max(0, settings.ANALYSIS_MAX_WARNINGS)
    added = 0
    for warning in warnings:
        if warning in result.warnings:
            continue
        if len(result.warnings) >= max_warnings:
            result.truncated = True
            break
        result.warnings.append(warning)
        added += 1
    return added


def merge_external_result(
    result: AnalysisResult,
    spec: ExternalAnalyzerSpec,
    external: SandboxAnalyzerResult,
) -> None:
    warning_count = _add_warnings(result, external.warnings)
    remaining = max(0, settings.ANALYSIS_MAX_FINDINGS - len(result.findings))
    accepted = external.findings[:remaining]
    findings_capped = external.findings_truncated or len(accepted) < len(external.findings)
    if findings_capped:
        external.truncated = True
    if external.truncated:
        result.truncated = True
    if findings_capped and _add_warnings(
        result,
        [
            make_warning(
                spec.name,
                "findings_truncated",
                "La limite de findings a été atteinte ; certains résultats peuvent manquer.",
            )
        ],
    ):
        warning_count += 1

    result.findings.extend(accepted)
    result.scanned_paths.update(external.scanned_paths)
    result.files_scanned = len(result.scanned_paths)
    result.severity_counts = severity_counts(result.findings)
    result.duration_ms += external.duration_ms

    status_payload = {
        "status": external.status,
        "findings": len(accepted),
        "files_scanned": len(external.scanned_paths),
        "warnings": warning_count,
        "truncated": external.truncated,
        "duration_ms": external.duration_ms,
        "sandboxed": True,
        "executes_project_code": spec.executes_project_code,
    }
    if external.reason:
        status_payload["reason"] = external.reason
    if external.status == "failed":
        status_payload["error"] = "L'analyseur sandbox a échoué."
    result.analyzer_status[spec.name] = status_payload


def run_sandbox_analyzers(
    result: AnalysisResult,
    *,
    sources: list[ProjectSource],
    run_id: str,
    specs: list[ExternalAnalyzerSpec] | None = None,
) -> None:
    specs = list(specs) if specs is not None else enabled_external_specs()
    if not specs:
        return

    scannable = [source for source in sources if not is_analyzer_config(source.path)]
    archive: SourceArchive | None = None
    archive_error = ""
    for spec in specs:
        applicable = [
            source
            for source in scannable
            if spec.languages is None or source.language in spec.languages
        ]
        if not applicable:
            result.analyzer_status[spec.name] = {
                "status": "skipped",
                "reason": "no_compatible_files",
                "findings": 0,
                "files_scanned": 0,
                "warnings": 0,
                "truncated": False,
                "duration_ms": 0,
                "sandboxed": True,
                "executes_project_code": spec.executes_project_code,
            }
            continue

        if archive is None and not archive_error:
            try:
                archive = build_archive_from_sources(
                    sources,
                    exclude_analyzer_configs=True,
                )
                _add_warnings(
                    result,
                    [make_warning("sandbox", "archive", warning) for warning in archive.warnings],
                )
            except SourcePackagingError as exc:
                archive_error = exc.code
                _add_warnings(
                    result,
                    [
                        make_warning(
                            spec.name,
                            "analyzer_unavailable",
                            "L'archive source n'a pas pu être préparée pour la sandbox.",
                        )
                    ],
                )
        if archive is None:
            result.analyzer_status[spec.name] = {
                "status": "failed",
                "reason": archive_error or "source_packaging_error",
                "findings": 0,
                "files_scanned": 0,
                "warnings": 0,
                "truncated": False,
                "duration_ms": 0,
                "sandboxed": True,
                "executes_project_code": spec.executes_project_code,
            }
            continue

        remaining = max(0, settings.ANALYSIS_MAX_FINDINGS - len(result.findings))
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
                "sandboxed": True,
                "executes_project_code": spec.executes_project_code,
            }
            continue

        external = run_external_analyzer(
            spec,
            archive=archive,
            sources=scannable,
            run_id=run_id,
            remaining=remaining,
        )
        merge_external_result(result, spec, external)

    result.all_failed = not any(
        status.get("status") == "completed" for status in result.analyzer_status.values()
    )
    result.severity_counts = severity_counts(result.findings)
    result.files_scanned = len(result.scanned_paths)


def sandbox_analyzer_status(spec: ExternalAnalyzerSpec) -> SandboxStatus:
    try:
        image = spec.image
    except UnsupportedFramework:
        return SandboxStatus(spec.name, False, "sandbox_misconfigured", "")
    return worker_sandbox_image_status(spec.name, image)
