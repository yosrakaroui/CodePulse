from __future__ import annotations

import shutil
from importlib import metadata, util

from django.conf import settings

from analysis.services.registry import AnalyzerSpec, enabled_specs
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
        "version": _version(spec.library),
        "limitations": list(spec.limitations),
        "reason": "",
    }


def _external_payload(
    *,
    name: str,
    label: str,
    description: str,
    binary: str | None,
    requires_network: bool,
    executes_project_code: bool,
    limitations: tuple[str, ...],
    enabled: bool = False,
    available: bool | None = None,
    languages: list[str] | None = None,
    applies_to_all_files: bool = False,
    reason: str = "",
) -> dict:
    if available is None:
        available = bool(binary) and shutil.which(binary) is not None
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


def capabilities_payload() -> dict:
    specs = enabled_specs()
    analyzers = [_spec_payload(spec) for spec in specs]
    analyzers.extend(
        [
            _external_payload(
                name="semgrep",
                label="Semgrep (facultatif)",
                description="Analyse multi-langages par règles ; non exécutée dans cette phase.",
                binary="semgrep",
                requires_network=True,
                executes_project_code=False,
                limitations=(
                    "Dépendance externe non installée et non requise.",
                    "Aucune règle distante n'est téléchargée.",
                ),
            ),
            _external_payload(
                name="eslint",
                label="ESLint (facultatif)",
                description="Analyse JavaScript/TypeScript ; non exécutée dans cette phase.",
                binary="eslint",
                requires_network=False,
                executes_project_code=True,
                limitations=(
                    "Les configurations et plugins ESLint peuvent exécuter du code.",
                    "Aucun fichier de configuration du projet n'est chargé.",
                ),
            ),
        ]
    )

    sonar = sonarqube_settings()
    sonar_ready = sonar.enabled and sonar.config is not None
    analyzers.append(
        _external_payload(
            name="sonarqube",
            label="Import SonarQube (facultatif)",
            description=(
                "Importe en lecture seule les issues d'une analyse SonarQube existante "
                "via l'API Web. Aucun scanner n'est lancé et aucune source n'est envoyée."
            ),
            binary=None,
            requires_network=sonar.enabled,
            executes_project_code=False,
            limitations=SONAR_LIMITATIONS,
            enabled=sonar.enabled,
            available=sonar_ready,
            languages=[],
            applies_to_all_files=True,
            reason=_sonarqube_reason(sonar),
        )
    )

    enabled_analyzers = [spec.name for spec in specs]
    if sonar_ready:
        enabled_analyzers.append("sonarqube")

    note = (
        "Le contenu importé est lu et analysé sans être exécuté. "
        "Le détecteur de secrets utilise une copie temporaire supprimée immédiatement."
    )
    if sonar_ready:
        note += (
            " L'import SonarQube lit uniquement l'API Web en lecture seule ; "
            "aucune source n'est envoyée et aucun scanner n'est lancé."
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
        },
        "execution": {
            "mode": "static_only",
            "project_code_executed": False,
            "network_access": sonar_ready,
            "external_analyzers_executed": False,
            "read_only_imports": ["sonarqube"] if sonar_ready else [],
            "source_egress": False,
            "secret_values_persisted": False,
            "note": note,
        },
        "disclaimer": DISCLAIMER,
    }
