from __future__ import annotations

import base64
import json
import logging
import ssl
import time
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass, field
from http.client import HTTPException
from typing import Any

from django.conf import settings

from analysis.services.analyzers.base import (
    FindingCollector,
    bounded_text,
    evidence_from_line,
    make_warning,
)
from findings.services.payloads import SEVERITY_ORDER, FindingPayload
from projects.services.sources import ProjectSource

logger = logging.getLogger("codepulse.analysis")

ANALYZER_NAME = "sonarqube"
PAGE_SIZE = 100
MAX_PAGES = 20
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_TIMEOUT_SECONDS = 60
MAX_ISSUES_CAP = 1000
SEARCH_PATH = "/api/issues/search"

SEVERITY_MAP = {
    "BLOCKER": "critical",
    "CRITICAL": "high",
    "HIGH": "high",
    "MAJOR": "medium",
    "MEDIUM": "medium",
    "MINOR": "low",
    "LOW": "low",
    "INFO": "info",
}
CATEGORY_MAP = {
    "VULNERABILITY": "security",
    "SECURITY_HOTSPOT": "security",
    "BUG": "reliability",
    "CODE_SMELL": "maintainability",
}
QUALITY_CATEGORY_MAP = {
    "SECURITY": "security",
    "RELIABILITY": "reliability",
    "MAINTAINABILITY": "quality",
}

FAILURE_MESSAGES = {
    "unauthorized": (
        "L'import SonarQube a été refusé par le serveur "
        "(authentification ou droits insuffisants)."
    ),
    "not_found": "Le serveur SonarQube ou la ressource demandée est introuvable.",
    "redirect_refused": "Le serveur SonarQube a tenté une redirection ; elle a été refusée.",
    "http_error": "Le serveur SonarQube a renvoyé une erreur HTTP.",
    "timeout": "Le serveur SonarQube n'a pas répondu dans le délai imparti.",
    "unreachable": "Le serveur SonarQube est injoignable.",
    "invalid_response": "La réponse du serveur SonarQube est invalide.",
    "response_too_large": "La réponse du serveur SonarQube dépasse la taille maximale autorisée.",
    "internal_error": "L'import SonarQube a échoué pour une raison interne.",
}
CONFIG_MESSAGES = {
    "url_missing": "SONARQUBE_URL n'est pas configurée ; aucun appel n'a été effectué.",
    "url_invalid": "SONARQUBE_URL est invalide ; aucun appel n'a été effectué.",
    "insecure_http_refused": (
        "SONARQUBE_URL utilise HTTP sans autorisation explicite ; aucun appel n'a été effectué."
    ),
}

SONAR_LIMITATIONS = (
    "L'import des issues utilise l'API Web SonarQube en lecture seule.",
    "Si le scanner facultatif est activé, les sources filtrées sont envoyées au "
    "serveur SonarQube configuré ; le code du projet n'est jamais exécuté par Django.",
    "Le scanner s'exécute dans la sandbox Docker avec une configuration applicative "
    "imposée ; sonar-project.properties du projet est ignoré.",
    "Seuls les fichiers présents dans le projet CodePulseAI sont conservés à l'import.",
    "Le jeton est fourni uniquement par variable d'environnement et n'est jamais journalisé.",
)

DEFAULT_REMEDIATION = "Corriger le code conformément à la règle SonarQube associée."


@dataclass(frozen=True, slots=True)
class SonarQubeConfig:
    base_url: str
    token: str
    timeout_seconds: int
    verify_tls: bool
    max_issues: int


@dataclass(frozen=True, slots=True)
class SonarQubeSettings:
    enabled: bool
    config: SonarQubeConfig | None
    reason: str
    token_configured: bool


@dataclass
class SonarImportResult:
    status: str
    reason: str = ""
    findings: list[FindingPayload] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    truncated: bool = False
    duration_ms: int = 0
    pages: int = 0
    ignored_components: int = 0
    total_issues: int = 0


class _SonarRequestError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _normalize_base_url(raw_url: str) -> tuple[str, str]:
    candidate = (raw_url or "").strip()
    if not candidate:
        return "", "url_missing"
    if any(char.isspace() or ord(char) < 32 for char in candidate):
        return "", "url_invalid"
    try:
        parts = urllib.parse.urlsplit(candidate)
        port = parts.port
    except ValueError:
        return "", "url_invalid"
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        return "", "url_invalid"
    if port is not None and port <= 0:
        return "", "url_invalid"
    if parts.username or parts.password:
        return "", "url_invalid"
    if parts.query or parts.fragment:
        return "", "url_invalid"
    path = parts.path.rstrip("/")
    if ".." in path.split("/"):
        return "", "url_invalid"
    if parts.scheme == "http" and not settings.SONARQUBE_ALLOW_INSECURE_HTTP:
        return "", "insecure_http_refused"
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, "", "")), ""


def sonarqube_settings() -> SonarQubeSettings:
    token = str(settings.SONARQUBE_TOKEN or "").strip()
    if not settings.SONARQUBE_ENABLED:
        return SonarQubeSettings(
            enabled=False,
            config=None,
            reason="disabled",
            token_configured=bool(token),
        )

    base_url, reason = _normalize_base_url(str(settings.SONARQUBE_URL or ""))
    if reason:
        return SonarQubeSettings(
            enabled=True,
            config=None,
            reason=reason,
            token_configured=bool(token),
        )

    config = SonarQubeConfig(
        base_url=base_url,
        token=token,
        timeout_seconds=max(1, min(int(settings.SONARQUBE_TIMEOUT_SECONDS), MAX_TIMEOUT_SECONDS)),
        verify_tls=bool(settings.SONARQUBE_VERIFY_TLS),
        max_issues=max(1, min(int(settings.SONARQUBE_MAX_ISSUES), MAX_ISSUES_CAP)),
    )
    return SonarQubeSettings(
        enabled=True,
        config=config,
        reason="",
        token_configured=bool(token),
    )


def _ssl_context(verify_tls: bool) -> ssl.SSLContext:
    context = ssl.create_default_context()
    if not verify_tls:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    return context


def _http_error_reason(code: int) -> str:
    if code in {401, 403}:
        return "unauthorized"
    if code == 404:
        return "not_found"
    if 300 <= code < 400:
        return "redirect_refused"
    return "http_error"


def _fetch_page(
    config: SonarQubeConfig,
    project_key: str,
    page: int,
) -> dict[str, Any]:
    query = urllib.parse.urlencode(
        {
            "componentKeys": project_key,
            "resolved": "false",
            "p": str(page),
            "ps": str(PAGE_SIZE),
        }
    )
    # Le schéma http(s) a été validé par _normalize_base_url ; aucune URL utilisateur ici.
    request = urllib.request.Request(  # noqa: S310
        f"{config.base_url}{SEARCH_PATH}?{query}",
        headers={
            "Accept": "application/json",
            "User-Agent": f"CodePulseAI/{settings.APP_VERSION}",
        },
        method="GET",
    )
    if config.token:
        credentials = base64.b64encode(f"{config.token}:".encode()).decode("ascii")
        request.add_header("Authorization", f"Basic {credentials}")

    handlers: list[urllib.request.BaseHandler] = [_NoRedirectHandler()]
    if config.base_url.startswith("https://"):
        handlers.append(urllib.request.HTTPSHandler(context=_ssl_context(config.verify_tls)))
    opener = urllib.request.build_opener(*handlers)

    try:
        with opener.open(request, timeout=config.timeout_seconds) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        raise _SonarRequestError(_http_error_reason(exc.code)) from None
    except TimeoutError:
        raise _SonarRequestError("timeout") from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise _SonarRequestError("timeout") from None
        raise _SonarRequestError("unreachable") from None
    except (OSError, HTTPException):
        raise _SonarRequestError("unreachable") from None

    if len(body) > MAX_RESPONSE_BYTES:
        raise _SonarRequestError("response_too_large")
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise _SonarRequestError("invalid_response") from None
    if not isinstance(payload, dict) or not isinstance(payload.get("issues"), list):
        raise _SonarRequestError("invalid_response")
    return payload


def _positive_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def _component_path(component: str, project_key: str) -> str:
    prefix = f"{project_key}:"
    if component.startswith(prefix):
        return component[len(prefix) :]
    return component


def _category(issue: dict[str, Any]) -> str:
    issue_type = str(issue.get("type") or "").upper()
    if issue_type in CATEGORY_MAP:
        return CATEGORY_MAP[issue_type]
    impacts = issue.get("impacts")
    if isinstance(impacts, list):
        qualities = {
            str(item.get("softwareQuality") or "").upper()
            for item in impacts
            if isinstance(item, dict)
        }
        for quality, category in QUALITY_CATEGORY_MAP.items():
            if quality in qualities:
                return category
    return "quality"


def _severity(issue: dict[str, Any]) -> str:
    raw = str(issue.get("severity") or "").upper()
    if raw in SEVERITY_MAP:
        return SEVERITY_MAP[raw]
    impacts = issue.get("impacts")
    if isinstance(impacts, list):
        candidates = [
            SEVERITY_MAP[str(item.get("severity") or "").upper()]
            for item in impacts
            if isinstance(item, dict) and str(item.get("severity") or "").upper() in SEVERITY_MAP
        ]
        if candidates:
            return min(candidates, key=lambda value: SEVERITY_ORDER[value])
    return "info"


def _issue_payload(
    issue: dict[str, Any],
    *,
    project_key: str,
    sources_by_path: dict[str, ProjectSource],
    line_cache: dict[str, list[str]],
    evidence_limit: int,
) -> FindingPayload | None:
    component = issue.get("component")
    rule = issue.get("rule")
    if not isinstance(component, str) or not isinstance(rule, str) or not rule.strip():
        return None

    path = _component_path(component, project_key)
    if path not in sources_by_path:
        return None

    text_range = issue.get("textRange")
    if not isinstance(text_range, dict):
        text_range = {}
    line_start = _positive_int(issue.get("line")) or _positive_int(text_range.get("startLine"))
    line_end = _positive_int(text_range.get("endLine")) if line_start else None
    if line_end is not None and line_end < line_start:
        line_end = line_start
    offset = text_range.get("startOffset")
    column_start = (
        offset + 1
        if isinstance(offset, int) and not isinstance(offset, bool) and offset >= 0
        else None
    )

    if path not in line_cache:
        line_cache[path] = sources_by_path[path].content.splitlines()
    evidence = evidence_from_line(line_cache[path], line_start, evidence_limit)

    issue_key = issue.get("issueKey") or issue.get("key") or ""
    issue_type = str(issue.get("type") or "").upper()
    raw_severity = str(issue.get("severity") or "").upper()
    message = issue.get("message")
    if not isinstance(message, str) or not message.strip():
        message = "Issue importée depuis SonarQube."

    return FindingPayload(
        analyzer=ANALYZER_NAME,
        rule_id=f"SONAR-{rule.strip()}"[:64],
        category=_category(issue),
        severity=_severity(issue),
        confidence="medium",
        title=bounded_text(f"SonarQube : {rule.strip()}", 200),
        message=bounded_text(message, 1000),
        remediation=DEFAULT_REMEDIATION,
        file_path=path,
        line_start=line_start,
        line_end=line_end,
        column_start=column_start,
        evidence=evidence,
        metadata={
            "source": "sonarqube",
            "issue_key": bounded_text(issue_key, 100),
            "rule": bounded_text(rule.strip(), 200),
            "type": issue_type,
            "status": bounded_text(issue.get("status") or "", 40),
            "sonar_severity": raw_severity,
            "sonar_project": bounded_text(project_key, 200),
        },
    )


def import_sonarqube_issues(
    *,
    project_key: str,
    sources: Sequence[ProjectSource],
    remaining: int,
) -> SonarImportResult | None:
    started = time.monotonic()

    def elapsed_ms() -> int:
        return int((time.monotonic() - started) * 1000)

    integration = sonarqube_settings()
    if not integration.enabled:
        return None

    key = (project_key or "").strip()
    if not key:
        return SonarImportResult(
            status="skipped",
            reason="project_key_missing",
            duration_ms=elapsed_ms(),
        )

    config = integration.config
    if config is None:
        warning = make_warning(
            ANALYZER_NAME,
            "not_configured",
            CONFIG_MESSAGES.get(
                integration.reason,
                "L'import SonarQube est mal configuré ; aucun appel n'a été effectué.",
            ),
        )
        return SonarImportResult(
            status="skipped",
            reason=integration.reason or "not_configured",
            warnings=[warning],
            duration_ms=elapsed_ms(),
        )

    if remaining <= 0:
        return SonarImportResult(
            status="skipped",
            reason="limit_reached",
            truncated=True,
            duration_ms=elapsed_ms(),
        )

    sources_by_path = {source.path: source for source in sources}
    line_cache: dict[str, list[str]] = {}
    evidence_limit = settings.ANALYSIS_EVIDENCE_MAX_CHARS
    collector = FindingCollector(
        analyzer=ANALYZER_NAME,
        max_findings=min(remaining, config.max_issues),
        per_file_max=settings.ANALYSIS_MAX_FINDINGS_PER_FILE,
    )
    warnings: list[dict] = []
    page = 1
    pages = 0
    processed = 0
    total = 0
    ignored_components = 0

    try:
        while page <= MAX_PAGES:
            payload = _fetch_page(config, key, page)
            issues = payload["issues"]
            total_value = payload.get("total")
            if (
                isinstance(total_value, int)
                and not isinstance(total_value, bool)
                and total_value >= 0
            ):
                total = total_value
            else:
                total = processed + len(issues)
            pages = page
            if not issues:
                break

            for issue in issues:
                if collector.full:
                    break
                processed += 1
                if not isinstance(issue, dict):
                    continue
                payload_finding = _issue_payload(
                    issue,
                    project_key=key,
                    sources_by_path=sources_by_path,
                    line_cache=line_cache,
                    evidence_limit=evidence_limit,
                )
                if payload_finding is None:
                    component = issue.get("component")
                    if isinstance(component, str) and _component_path(component, key) not in (
                        sources_by_path
                    ):
                        ignored_components += 1
                    continue
                collector.add(payload_finding)

            if collector.full:
                break
            if len(issues) < PAGE_SIZE or page * PAGE_SIZE >= total:
                break
            page += 1
        else:
            collector.truncated = True
    except _SonarRequestError as exc:
        return SonarImportResult(
            status="failed",
            reason=exc.reason,
            warnings=[
                make_warning(
                    ANALYZER_NAME,
                    exc.reason,
                    FAILURE_MESSAGES.get(exc.reason, FAILURE_MESSAGES["http_error"]),
                )
            ],
            duration_ms=elapsed_ms(),
            pages=pages,
            ignored_components=ignored_components,
            total_issues=total,
        )
    except Exception as exc:
        logger.error("Import SonarQube en échec (%s)", type(exc).__name__)
        return SonarImportResult(
            status="failed",
            reason="internal_error",
            warnings=[
                make_warning(
                    ANALYZER_NAME,
                    "internal_error",
                    FAILURE_MESSAGES["internal_error"],
                )
            ],
            duration_ms=elapsed_ms(),
            pages=pages,
            ignored_components=ignored_components,
            total_issues=total,
        )

    truncated = collector.truncated or (collector.full and total > processed)
    if ignored_components:
        warnings.append(
            make_warning(
                ANALYZER_NAME,
                "unknown_components",
                "Certaines issues SonarQube référencent des fichiers absents du projet "
                "et ont été ignorées.",
            )
        )
    if truncated:
        warnings.append(
            make_warning(
                ANALYZER_NAME,
                "findings_truncated",
                "La limite de findings a été atteinte ; certains résultats SonarQube "
                "peuvent manquer.",
            )
        )

    return SonarImportResult(
        status="completed",
        findings=collector.findings,
        warnings=warnings,
        truncated=truncated,
        duration_ms=elapsed_ms(),
        pages=pages,
        ignored_components=ignored_components,
        total_issues=total,
    )
