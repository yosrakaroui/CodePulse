from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field

from django.conf import settings

from analysis.services.sonarqube import SonarQubeConfig, sonarqube_settings
from common.masking import mask_secrets
from testing.services.exceptions import SandboxUnavailable
from testing.services.frameworks import IMAGE_NAME_RE
from testing.services.packaging import SourceArchive
from testing.services.sandbox import run_sandbox_command, sandbox_image_status

logger = logging.getLogger("codepulse.analysis")

SONAR_CONTAINER_PREFIX = "codepulse-analysis-sonarqube-"
SONAR_CONFIG_PATH = "/opt/codepulse/sonar/sonar-project.properties"
PROJECT_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.:-]{0,254}$")
# Le moteur Sonar + le pont Node.js des analyseurs JS/TS dépassent 1 Gio ;
# 1,5 Gio est le minimum vérifié avec un tas Node borné à 512 Mio.
SCANNER_MEMORY_MB = 1536
SCANNER_TMP_BYTES = 512 * 1024 * 1024


@dataclass(frozen=True, slots=True)
class SonarScannerSettings:
    enabled: bool
    available: bool
    reason: str
    image: str
    timeout_seconds: int


@dataclass
class SonarScannerResult:
    status: str
    reason: str = ""
    duration_ms: int = 0
    exit_code: int | None = None
    timed_out: bool = False
    warnings: list[dict] = field(default_factory=list)


def sonar_scanner_settings() -> SonarScannerSettings:
    integration = sonarqube_settings()
    image = str(getattr(settings, "SANDBOX_SONAR_IMAGE", "") or "")
    timeout = max(1, min(900, int(settings.SONARQUBE_SCANNER_TIMEOUT_SECONDS)))
    enabled = bool(settings.SONARQUBE_SCANNER_ENABLED and integration.enabled)
    if not enabled:
        reason = (
            "scanner_disabled" if not settings.SONARQUBE_SCANNER_ENABLED else "sonarqube_disabled"
        )
        return SonarScannerSettings(False, False, reason, image, timeout)
    if integration.config is None:
        return SonarScannerSettings(
            True, False, integration.reason or "not_configured", image, timeout
        )
    if not integration.token_configured:
        return SonarScannerSettings(True, False, "token_missing", image, timeout)
    if not IMAGE_NAME_RE.fullmatch(image):
        return SonarScannerSettings(True, False, "sandbox_misconfigured", image, timeout)

    status = sandbox_image_status(image, "sonarqube")
    if not status.available:
        return SonarScannerSettings(True, False, status.reason, image, timeout)
    return SonarScannerSettings(True, True, "", image, timeout)


def valid_project_key(project_key: str) -> bool:
    return bool(PROJECT_KEY_RE.fullmatch((project_key or "").strip()))


def sonar_scanner_command(config: SonarQubeConfig, project_key: str) -> tuple[str, ...]:
    quality_gate_timeout = max(30, min(600, config.timeout_seconds * 12))
    return (
        "sonar-scanner",
        f"-Dproject.settings={SONAR_CONFIG_PATH}",
        f"-Dsonar.projectKey={project_key}",
        f"-Dsonar.host.url={config.base_url}",
        "-Dsonar.qualitygate.wait=true",
        f"-Dsonar.qualitygate.timeout={quality_gate_timeout}",
    )


def run_sonar_scanner(
    *,
    archive: SourceArchive,
    run_id: str,
    project_key: str,
) -> SonarScannerResult:
    integration = sonarqube_settings()
    settings_payload = sonar_scanner_settings()
    if not settings_payload.enabled:
        return SonarScannerResult(
            status="skipped" if not settings_payload.enabled else "unavailable",
            reason=settings_payload.reason,
        )
    if not settings_payload.available:
        return SonarScannerResult(
            status="unavailable",
            reason=settings_payload.reason,
            warnings=[
                {
                    "analyzer": "sonarqube",
                    "code": "scanner_unavailable",
                    "message": "Le scanner SonarQube sandboxé n'est pas disponible.",
                }
            ],
        )
    key = (project_key or "").strip()
    if not valid_project_key(key):
        return SonarScannerResult(
            status="skipped",
            reason="project_key_missing" if not key else "project_key_invalid",
            warnings=[
                {
                    "analyzer": "sonarqube",
                    "code": "project_key_missing",
                    "message": "Aucune clé de projet SonarQube valide n'est configurée.",
                }
            ],
        )
    config = integration.config
    if config is None:
        return SonarScannerResult(status="unavailable", reason="not_configured")

    try:
        result = run_sandbox_command(
            image=settings_payload.image,
            command=sonar_scanner_command(config, key),
            archive=archive,
            run_id=run_id,
            prefix=SONAR_CONTAINER_PREFIX,
            network=settings.SANDBOX_SONAR_NETWORK,
            env_passthrough=("SONAR_TOKEN", "SONAR_USER_HOME", "NO_COLOR"),
            env={
                "SONAR_TOKEN": config.token,
                # tmpfs du conteneur jetable, jamais un chemin de l'hôte.
                "SONAR_USER_HOME": "/tmp/.sonar",  # noqa: S108
                "NO_COLOR": "1",
            },
            timeout_seconds=settings_payload.timeout_seconds,
            check_status=False,
            memory_mb=SCANNER_MEMORY_MB,
            tmp_bytes=SCANNER_TMP_BYTES,
        )
    except SandboxUnavailable as exc:
        return SonarScannerResult(
            status="unavailable",
            reason=exc.code,
            warnings=[
                {
                    "analyzer": "sonarqube",
                    "code": "scanner_unavailable",
                    "message": mask_secrets(str(exc)),
                }
            ],
        )
    except Exception:
        logger.error("Scanner SonarQube en échec interne")
        return SonarScannerResult(
            status="failed",
            reason="internal_error",
            warnings=[
                {
                    "analyzer": "sonarqube",
                    "code": "scanner_failed",
                    "message": "Le scanner SonarQube a échoué pour une raison interne.",
                }
            ],
        )

    warnings: list[dict] = []
    if result.timed_out:
        return SonarScannerResult(
            status="failed",
            reason="scanner_timeout",
            duration_ms=result.duration_ms,
            exit_code=result.exit_code,
            timed_out=True,
            warnings=[
                {
                    "analyzer": "sonarqube",
                    "code": "scanner_timeout",
                    "message": "Le scanner SonarQube a dépassé le délai maximal.",
                }
            ],
        )
    if result.docker_error:
        return SonarScannerResult(
            status="failed",
            reason="sandbox_unavailable",
            duration_ms=result.duration_ms,
            exit_code=result.exit_code,
            warnings=[
                {
                    "analyzer": "sonarqube",
                    "code": "scanner_failed",
                    "message": "Le moteur Docker a refusé l'exécution du scanner.",
                }
            ],
        )
    if not result.cleaned:
        warnings.append(
            {
                "analyzer": "sonarqube",
                "code": "cleanup_failed",
                "message": "Le conteneur du scanner n'a pas pu être supprimé automatiquement.",
            }
        )
    if result.exit_code not in (0, 1):
        return SonarScannerResult(
            status="failed",
            reason="scanner_failed",
            duration_ms=result.duration_ms,
            exit_code=result.exit_code,
            warnings=[
                *warnings,
                {
                    "analyzer": "sonarqube",
                    "code": "scanner_failed",
                    "message": "Le scanner SonarQube n'a pas pu publier l'analyse.",
                },
            ],
        )
    if result.exit_code == 1:
        warnings.append(
            {
                "analyzer": "sonarqube",
                "code": "quality_gate_failed",
                "message": "Le quality gate SonarQube a échoué ; les issues restent importées.",
            }
        )
    return SonarScannerResult(
        status="completed",
        duration_ms=result.duration_ms,
        exit_code=result.exit_code,
        warnings=warnings,
    )
