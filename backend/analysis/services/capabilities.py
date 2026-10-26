from __future__ import annotations

from importlib import metadata, util

from django.conf import settings

from analysis.services.registry import AnalyzerSpec, enabled_specs
from analysis.services.sandbox_analyzers import (
    ESLINT_SPEC,
    SEMGREP_SPEC,
    enabled_external_specs,
    sandbox_analyzer_status,
)
from analysis.services.sonar_scanner import (
    SCANNER_MEMORY_MB,
    SCANNER_TMP_BYTES,
    sonar_scanner_settings,
)
from analysis.services.sonarqube import SONAR_LIMITATIONS, sonarqube_settings

DISCLAIMER = (
    "Les findings sont des motifs heuristiques à vérifier, pas des vulnérabilités confirmées. "
    "Une absence de finding ne garantit pas l'absence de vulnérabilité."
)

EXTERNAL_DISABLED_REASON = (
    "Désactivé dans cette phase : aucun outil externe n'est lancé, afin de ne pas "
    "exécuter de configuration ou de plugin fourni par le projet."
)


def _version(distribution: str | None) -> str | None:
    if not distribution:
        return None
    try:
        return metadata.version(distribution)
    except metadata.PackageNotFoundError:
        return None


def _available(library: str | None) -> bool:
    if not library:
        return True
    try:
        return util.find_spec(library.replace("-", "_")) is not None
    except (ImportError, ValueError):
        return False


def _spec_payload(spec: AnalyzerSpec) -> dict:
    return {
        "name": spec.name,
        "label": spec.label,
        "description": spec.description,
        "kind": "builtin",
        "enabled": True,
        "available": _available(spec.library),
        "languages": sorted(spec.languages) if spec.languages else [],
        "applies_to_all_files": spec.languages is None,
        "requires_network": False,
        "executes_project_code": False,
        "sandboxed": False,
        "version": _version(spec.library),
        "limitations": list(spec.limitations),
        "reason": "",
    }


def _external_payload(
    *,
    name: str,
    label: str,
    description: str,
    requires_network: bool,
    executes_project_code: bool,
    limitations: tuple[str, ...],
    enabled: bool = False,
    available: bool | None = None,
    languages: list[str] | None = None,
    applies_to_all_files: bool = False,
    reason: str = "",
    sandboxed: bool = False,
) -> dict:
    if available is None:
        available = False
    return {
        "name": name,
        "label": label,
        "description": description,
        "kind": "external",
        "enabled": enabled,
        "available": available,
        "languages": (
            languages if languages is not None else ["python", "javascript", "typescript"]
        ),
        "applies_to_all_files": applies_to_all_files,
        "requires_network": requires_network,
        "executes_project_code": executes_project_code,
        "sandboxed": sandboxed,
        "version": None,
        "limitations": list(limitations),
        "reason": reason or EXTERNAL_DISABLED_REASON,
    }


def _sonarqube_reason(sonar) -> str:
    if not sonar.enabled:
        return "Désactivé : aucun appel réseau n'est effectué vers SonarQube."
    if sonar.reason == "url_missing":
        return "SONARQUBE_URL est vide ; aucun appel ne sera effectué."
    if sonar.reason == "url_invalid":
        return "SONARQUBE_URL est invalide ; aucun appel ne sera effectué."
    if sonar.reason == "insecure_http_refused":
        return (
            "HTTP non chiffré refusé ; utilisez HTTPS ou "
            "SONARQUBE_ALLOW_INSECURE_HTTP=true en développement."
        )
    return ""


def available_analyzer_names() -> list[str]:
    """Analyseurs réellement sélectionnables pour une exécution."""
    return [
        analyzer["name"]
        for analyzer in capabilities_payload()["analyzers"]
        if analyzer["enabled"] and analyzer["available"]
    ]


def capabilities_payload() -> dict:
    specs = enabled_specs()
    analyzers = [_spec_payload(spec) for spec in specs]
    for external_spec, limitations in (
        (SEMGREP_SPEC, SEMGREP_SPEC.limitations),
        (ESLINT_SPEC, ESLINT_SPEC.limitations),
    ):
        status = sandbox_analyzer_status(external_spec)
        enabled = external_spec.enabled
        if not enabled:
            reason = (
                f"Désactivé : définir {external_spec.enabled_setting}=true pour "
                "l'exécuter dans la sandbox."
            )
        elif not status.available:
            reason = {
                "sandbox_disabled": "Sandbox Docker désactivée sur cette instance.",
                "docker_unavailable": "Moteur Docker de la sandbox inaccessible.",
                "image_missing": "Image de sandbox non construite.",
                "sandbox_misconfigured": "Image de sandbox mal configurée.",
            }.get(status.reason, "Sandbox de cet analyseur indisponible.")
        else:
            reason = ""
        analyzers.append(
            _external_payload(
                name=external_spec.name,
                label=external_spec.label,
                description=external_spec.description,
                requires_network=False,
                executes_project_code=external_spec.executes_project_code,
                limitations=limitations,
                enabled=enabled,
                available=enabled and status.available,
                languages=sorted(external_spec.languages or []),
                applies_to_all_files=external_spec.languages is None,
                reason=reason,
                sandboxed=True,
            )
        )

    sonar = sonarqube_settings()
    sonar_ready = sonar.enabled and sonar.config is not None
    scanner = sonar_scanner_settings()
    analyzers.append(
        _external_payload(
            name="sonarqube",
            label="Import et scanner SonarQube (facultatif)",
            description=(
                "Importe en lecture seule les issues de l'API Web SonarQube. Le scanner "
                "facultatif génère l'analyse dans la sandbox et envoie les sources "
                "filtrées au serveur configuré."
            ),
            requires_network=sonar.enabled,
            executes_project_code=False,
            limitations=SONAR_LIMITATIONS,
            enabled=sonar.enabled,
            available=sonar_ready,
            languages=[],
            applies_to_all_files=True,
            reason=_sonarqube_reason(sonar),
            sandboxed=scanner.enabled,
        )
    )

    enabled_analyzers = [spec.name for spec in specs]
    enabled_analyzers.extend(spec.name for spec in enabled_external_specs())
    if sonar_ready:
        enabled_analyzers.append("sonarqube")

    sandboxed_analyzers = [
        spec.name for spec in enabled_external_specs() if sandbox_analyzer_status(spec).available
    ]
    note = (
        "Semgrep et ESLint s'exécutent uniquement dans la sandbox Docker, sans réseau "
        "et avec une configuration applicative ; les configurations du projet sont ignorées. "
        "Le détecteur de secrets utilise une copie temporaire supprimée immédiatement."
    )
    if sonar_ready:
        note += " L'import SonarQube lit l'API Web en lecture seule."
    if scanner.enabled:
        note += (
            " Le scanner SonarQube sandboxé envoie les sources filtrées au serveur "
            "SonarQube configuré ; aucun code du projet n'est exécuté."
        )

    return {
        "analyzers": analyzers,
        "enabled_analyzers": enabled_analyzers,
        "limits": {
            "max_findings": settings.ANALYSIS_MAX_FINDINGS,
            "max_findings_per_file": settings.ANALYSIS_MAX_FINDINGS_PER_FILE,
            "max_warnings": settings.ANALYSIS_MAX_WARNINGS,
            "max_evidence_chars": settings.ANALYSIS_EVIDENCE_MAX_CHARS,
            "complexity_threshold": settings.ANALYSIS_COMPLEXITY_THRESHOLD,
            "maintainability_threshold": settings.ANALYSIS_MAINTAINABILITY_THRESHOLD,
            "max_file_bytes": settings.MAX_PROJECT_FILE_BYTES,
            "stale_run_seconds": settings.ANALYSIS_STALE_SECONDS,
            "task_time_limit_seconds": settings.CELERY_TASK_TIME_LIMIT,
            "sonarqube_max_issues": settings.SONARQUBE_MAX_ISSUES,
            "sonarqube_timeout_seconds": settings.SONARQUBE_TIMEOUT_SECONDS,
            "semgrep_timeout_seconds": settings.SEMGREP_TIMEOUT_SECONDS,
            "eslint_timeout_seconds": settings.ESLINT_TIMEOUT_SECONDS,
            "sonarqube_scanner_timeout_seconds": settings.SONARQUBE_SCANNER_TIMEOUT_SECONDS,
            "sonarqube_scanner_memory_mb": SCANNER_MEMORY_MB,
            "sonarqube_scanner_tmp_bytes": SCANNER_TMP_BYTES,
        },
        "execution": {
            "mode": (
                "static_and_sandbox"
                if enabled_external_specs() or scanner.enabled
                else "static_only"
            ),
            "project_code_executed": False,
            "network_access": sonar_ready or scanner.enabled,
            "external_analyzers_executed": bool(sandboxed_analyzers),
            "sandboxed_analyzers": sandboxed_analyzers,
            "sonarqube_scanner": {
                "enabled": scanner.enabled,
                "available": scanner.available,
                "reason": scanner.reason,
            },
            "read_only_imports": ["sonarqube"] if sonar_ready else [],
            "source_egress": scanner.enabled and scanner.available,
            "secret_values_persisted": False,
            "note": note,
        },
        "disclaimer": DISCLAIMER,
    }
