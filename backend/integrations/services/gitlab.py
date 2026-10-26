"""Client GitLab en lecture seule (API REST v4).

Aucune écriture, aucun déclenchement de pipeline. Le jeton reste côté serveur et
n'est jamais journalisé ni renvoyé au frontend.
"""

from __future__ import annotations

import hashlib
import json
import logging
import ssl
import urllib.error
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from http.client import HTTPException
from typing import Any

from django.conf import settings
from django.core.cache import cache

from projects.validators import is_valid_gitlab_project_path

logger = logging.getLogger("codepulse.integrations")

MAX_TIMEOUT_SECONDS = 30
MAX_RESPONSE_BYTES = 4 * 1024 * 1024
MAX_CACHE_SECONDS = 300
MAX_LIST_PAGES = 10
MAX_PIPELINES = 50
MAX_JOBS = 500
MAX_JOBS_PAGE_SIZE = 100
MAX_ENVIRONMENTS = 100
MAX_DEPLOYMENTS = 100
ENRICH_WORKERS = 4

CONFIG_MESSAGES = {
    "disabled": "L'intégration GitLab est désactivée (GITLAB_ENABLED=false).",
    "token_missing": ("GITLAB_TOKEN n'est pas configuré ; aucun appel à GitLab n'a été effectué."),
    "url_missing": "GITLAB_URL n'est pas configurée ; aucun appel à GitLab n'a été effectué.",
    "url_invalid": "GITLAB_URL est invalide ; aucun appel à GitLab n'a été effectué.",
    "host_not_allowed": (
        "L'hôte de GITLAB_URL n'est pas autorisé par GITLAB_ALLOWED_HOSTS ; "
        "aucun appel à GitLab n'a été effectué."
    ),
    "insecure_http_refused": (
        "GITLAB_URL utilise HTTP sans autorisation explicite ; aucun appel à GitLab "
        "n'a été effectué."
    ),
}

REQUEST_ERRORS = {
    "unauthorized": (
        "gitlab_authentication_failed",
        "GitLab a refusé le jeton configuré ou les droits sont insuffisants.",
        502,
    ),
    "not_found": (
        "gitlab_project_not_found",
        "Le projet GitLab est introuvable ou le jeton n'y a pas accès.",
        404,
    ),
    "redirect_refused": (
        "gitlab_redirect_refused",
        "GitLab a tenté une redirection ; elle a été refusée.",
        502,
    ),
    "timeout": (
        "gitlab_unavailable",
        "GitLab n'a pas répondu dans le délai imparti.",
        503,
    ),
    "unreachable": (
        "gitlab_unavailable",
        "GitLab est injoignable.",
        503,
    ),
    "invalid_response": (
        "gitlab_invalid_response",
        "La réponse de GitLab est invalide.",
        502,
    ),
    "response_too_large": (
        "gitlab_invalid_response",
        "La réponse de GitLab dépasse la taille maximale autorisée.",
        502,
    ),
    "rate_limited": (
        "gitlab_rate_limited",
        "GitLab limite le débit de l'API ; réessayez dans quelques instants.",
        503,
    ),
    "http_error": (
        "gitlab_error",
        "GitLab a renvoyé une erreur HTTP.",
        502,
    ),
}


@dataclass(frozen=True, slots=True)
class GitLabConfig:
    base_url: str
    token: str
    timeout_seconds: int
    verify_tls: bool
    cache_seconds: int
    max_pages: int
    page_size: int
    enrich_limit: int


@dataclass(frozen=True, slots=True)
class GitLabSettings:
    enabled: bool
    configured: bool
    reason: str
    message: str
    base_url: str
    token_configured: bool
    config: GitLabConfig | None


class GitLabError(Exception):
    def __init__(
        self,
        code: str,
        message: str,
        http_status: int = 503,
        *,
        details: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = http_status
        self.details = details or {}


class GitLabRequestError(Exception):
    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _ssl_context(verify_tls: bool) -> ssl.SSLContext:
    context = ssl.create_default_context()
    if not verify_tls:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    return context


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
    if any(segment == ".." for segment in parts.path.split("/")):
        return "", "url_invalid"

    allowed = getattr(settings, "GITLAB_ALLOWED_HOSTS", []) or []
    if isinstance(allowed, str):
        allowed = [allowed]
    allowed_hosts = {host.strip().lower() for host in allowed if str(host).strip()}
    hostname = parts.hostname.lower()
    if not allowed_hosts or hostname not in allowed_hosts:
        return "", "host_not_allowed"

    if parts.scheme == "http" and not settings.GITLAB_ALLOW_INSECURE_HTTP:
        return "", "insecure_http_refused"
    path = parts.path.rstrip("/")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, path, "", "")), ""


def gitlab_settings() -> GitLabSettings:
    token = str(settings.GITLAB_TOKEN or "").strip()
    enabled = bool(settings.GITLAB_ENABLED)
    base_url, url_reason = _normalize_base_url(str(settings.GITLAB_URL or ""))
    reason = ""
    if not enabled:
        reason = "disabled"
    elif url_reason:
        reason = url_reason
    elif not token:
        reason = "token_missing"

    if reason:
        return GitLabSettings(
            enabled=enabled,
            configured=False,
            reason=reason,
            message=CONFIG_MESSAGES.get(reason, CONFIG_MESSAGES["disabled"]),
            base_url=base_url,
            token_configured=bool(token),
            config=None,
        )

    config = GitLabConfig(
        base_url=base_url,
        token=token,
        timeout_seconds=max(1, min(int(settings.GITLAB_TIMEOUT_SECONDS), MAX_TIMEOUT_SECONDS)),
        verify_tls=bool(settings.GITLAB_VERIFY_TLS),
        cache_seconds=max(0, min(int(settings.GITLAB_CACHE_SECONDS), MAX_CACHE_SECONDS)),
        max_pages=max(1, min(int(settings.GITLAB_MAX_PAGES), MAX_LIST_PAGES)),
        page_size=max(1, min(int(settings.GITLAB_PAGE_SIZE), MAX_PIPELINES)),
        enrich_limit=max(0, min(int(settings.GITLAB_ENRICH_LIMIT), MAX_PIPELINES)),
    )
    return GitLabSettings(
        enabled=True,
        configured=True,
        reason="",
        message="",
        base_url=base_url,
        token_configured=True,
        config=config,
    )


def gitlab_status_payload() -> dict[str, Any]:
    integration = gitlab_settings()
    return {
        "enabled": integration.enabled,
        "configured": integration.configured,
        "reason": integration.reason,
        "message": integration.message,
        "base_url": integration.base_url,
        "token_configured": integration.token_configured,
    }


def _configured_for_project(project) -> tuple[GitLabConfig, str]:
    integration = gitlab_settings()
    if not integration.configured or integration.config is None:
        raise GitLabError(
            "gitlab_not_configured",
            integration.message,
            details={"reason": integration.reason},
        )
    path = (getattr(project, "gitlab_project_path", "") or "").strip()
    if not path:
        raise GitLabError(
            "gitlab_project_path_missing",
            "Aucun chemin de projet GitLab n'est configuré pour ce projet.",
            http_status=409,
        )
    if not is_valid_gitlab_project_path(path):
        raise GitLabError(
            "gitlab_project_path_invalid",
            "Le chemin de projet GitLab enregistré pour ce projet est invalide.",
            http_status=409,
        )
    return integration.config, path


def _cache_key(base_url: str, path: str, query: dict[str, str]) -> str:
    material = json.dumps(
        [base_url, path, sorted(query.items())],
        ensure_ascii=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(material.encode("utf-8")).hexdigest()
    return f"gitlab:read:{digest}"


def _http_error_reason(code: int) -> str:
    if code in {401, 403}:
        return "unauthorized"
    if code == 404:
        return "not_found"
    if code == 429:
        return "rate_limited"
    if 300 <= code < 400:
        return "redirect_refused"
    return "http_error"


def _http_get(
    config: GitLabConfig,
    path: str,
    query: dict[str, str],
) -> tuple[Any, str]:
    url = f"{config.base_url}{path}"
    if query:
        url = f"{url}?{urllib.parse.urlencode(query)}"
    request = urllib.request.Request(  # noqa: S310 - base validée par _normalize_base_url
        url,
        headers={
            "Accept": "application/json",
            "User-Agent": f"CodePulseAI/{settings.APP_VERSION}",
            "PRIVATE-TOKEN": config.token,
        },
        method="GET",
    )
    handlers: list[urllib.request.BaseHandler] = [_NoRedirectHandler()]
    if config.base_url.startswith("https://"):
        handlers.append(urllib.request.HTTPSHandler(context=_ssl_context(config.verify_tls)))
    opener = urllib.request.build_opener(*handlers)

    try:
        with opener.open(request, timeout=config.timeout_seconds) as response:
            next_page = response.headers.get("X-Next-Page") or ""
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        reason = _http_error_reason(exc.code)
        exc.close()
        raise GitLabRequestError(reason) from None
    except TimeoutError:
        raise GitLabRequestError("timeout") from None
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, TimeoutError):
            raise GitLabRequestError("timeout") from None
        raise GitLabRequestError("unreachable") from None
    except (OSError, HTTPException):
        raise GitLabRequestError("unreachable") from None

    if len(body) > MAX_RESPONSE_BYTES:
        raise GitLabRequestError("response_too_large")
    try:
        payload = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        raise GitLabRequestError("invalid_response") from None
    if not isinstance(payload, (dict, list)):
        raise GitLabRequestError("invalid_response")
    return payload, str(next_page)


def _get_json(
    config: GitLabConfig,
    path: str,
    query: dict[str, str] | None = None,
) -> tuple[Any, str]:
    normalized_query = dict(query or {})
    if config.cache_seconds <= 0:
        return _http_get(config, path, normalized_query)
    key = _cache_key(config.base_url, path, normalized_query)
    cached = cache.get(key)
    if isinstance(cached, dict) and "payload" in cached:
        return cached["payload"], str(cached.get("next_page") or "")
    payload, next_page = _http_get(config, path, normalized_query)
    cache.set(key, {"payload": payload, "next_page": next_page}, config.cache_seconds)
    return payload, next_page


def _fetch_bounded_list(
    config: GitLabConfig,
    path: str,
    *,
    query: dict[str, str],
    page_size: int,
    max_items: int,
    max_pages: int,
) -> tuple[list[dict[str, Any]], bool]:
    items: list[dict[str, Any]] = []
    page = 1
    truncated = False
    while page <= max_pages:
        payload, next_page = _get_json(
            config,
            path,
            {**query, "per_page": str(page_size), "page": str(page)},
        )
        if not isinstance(payload, list):
            raise GitLabRequestError("invalid_response")
        valid = [item for item in payload if isinstance(item, dict)]
        items.extend(valid)
        if len(items) >= max_items:
            truncated = bool(len(items) > max_items or next_page or len(valid) >= page_size)
            break
        if len(valid) < page_size:
            break
        if not next_page:
            if page >= max_pages:
                truncated = True
                break
            page += 1
            continue
        try:
            next_number = int(next_page)
        except ValueError:
            raise GitLabRequestError("invalid_response") from None
        if next_number <= page:
            raise GitLabRequestError("invalid_response")
        if next_number > max_pages:
            truncated = True
            break
        page = next_number
    return items[:max_items], truncated


def _bounded_str(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return value.strip()[:limit]


def _positive_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        return None
    return value


def _seconds(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value < 0:
        return None
    return int(round(value))


def _project_web_url(config: GitLabConfig, project_path: str) -> str:
    return f"{config.base_url}/{urllib.parse.quote(project_path, safe='/')}"


def _raise_request_error(
    exc: GitLabRequestError,
    *,
    not_found_code: str | None = None,
    not_found_message: str | None = None,
) -> None:
    logger.warning("Lecture GitLab en échec (%s)", exc.reason)
    if exc.reason == "not_found" and not_found_code:
        raise GitLabError(
            not_found_code,
            not_found_message or REQUEST_ERRORS["not_found"][1],
            http_status=404,
            details={"reason": exc.reason},
        )
    code, message, http_status = REQUEST_ERRORS.get(exc.reason, REQUEST_ERRORS["http_error"])
    raise GitLabError(code, message, http_status=http_status, details={"reason": exc.reason})


def _pipeline_summary(
    config: GitLabConfig,
    project_path: str,
    raw: dict[str, Any],
    *,
    detail: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    pipeline_id = _positive_int(raw.get("id"))
    if pipeline_id is None:
        return None
    source = detail if isinstance(detail, dict) else raw
    sha = _bounded_str(source.get("sha") or raw.get("sha"), 64)
    short_id = _bounded_str(source.get("short_id") or raw.get("short_id"), 20) or sha[:8]
    duration = _seconds(source.get("duration"))
    if duration is None:
        duration = _seconds(raw.get("duration"))
    return {
        "id": pipeline_id,
        "iid": _positive_int(source.get("iid") or raw.get("iid")),
        "status": _bounded_str(source.get("status") or raw.get("status"), 40) or "unknown",
        "branch": _bounded_str(source.get("ref") or raw.get("ref"), 255),
        "commit_sha": sha,
        "commit_short_id": short_id,
        "duration_seconds": duration,
        "source": _bounded_str(source.get("source") or raw.get("source"), 40),
        "created_at": _bounded_str(source.get("created_at") or raw.get("created_at"), 40) or None,
        "updated_at": _bounded_str(source.get("updated_at") or raw.get("updated_at"), 40) or None,
        "finished_at": _bounded_str(source.get("finished_at"), 40) or None,
        "link": f"{_project_web_url(config, project_path)}/-/pipelines/{pipeline_id}",
    }


def _job_summary(
    config: GitLabConfig,
    project_path: str,
    raw: dict[str, Any],
) -> dict[str, Any] | None:
    job_id = _positive_int(raw.get("id"))
    if job_id is None:
        return None
    return {
        "id": job_id,
        "name": _bounded_str(raw.get("name"), 200) or f"Job {job_id}",
        "stage": _bounded_str(raw.get("stage"), 100) or "default",
        "status": _bounded_str(raw.get("status"), 40) or "unknown",
        "duration_seconds": _seconds(raw.get("duration")),
        "allow_failure": bool(raw.get("allow_failure")),
        "created_at": _bounded_str(raw.get("created_at"), 40) or None,
        "started_at": _bounded_str(raw.get("started_at"), 40) or None,
        "finished_at": _bounded_str(raw.get("finished_at"), 40) or None,
        "link": f"{_project_web_url(config, project_path)}/-/jobs/{job_id}",
    }


def _enrich_pipelines(
    config: GitLabConfig,
    project_path: str,
    summaries: list[dict[str, Any]],
) -> None:
    if config.enrich_limit <= 0 or not summaries:
        return
    encoded = urllib.parse.quote(project_path, safe="")
    candidates = summaries[: config.enrich_limit]

    def fetch(summary: dict[str, Any]) -> dict[str, Any] | None:
        try:
            payload, _ = _get_json(
                config,
                f"/api/v4/projects/{encoded}/pipelines/{summary['id']}",
            )
        except GitLabRequestError:
            return None
        return payload if isinstance(payload, dict) else None

    try:
        with ThreadPoolExecutor(max_workers=min(ENRICH_WORKERS, len(candidates))) as executor:
            details = list(executor.map(fetch, candidates))
    except Exception:
        logger.warning("Enrichissement GitLab interrompu", exc_info=False)
        return

    for summary, detail in zip(candidates, details, strict=False):
        if detail is None:
            continue
        enriched = _pipeline_summary(config, project_path, detail, detail=detail)
        if enriched is None:
            continue
        summary["duration_seconds"] = enriched["duration_seconds"]
        summary["finished_at"] = enriched["finished_at"]
        if enriched["status"] != "unknown":
            summary["status"] = enriched["status"]


def _envelope(
    config: GitLabConfig,
    project_path: str,
    *,
    truncated: bool,
    **extra: Any,
) -> dict[str, Any]:
    return {
        "configured": True,
        "read_only": True,
        "reason": "",
        "message": "",
        "project_path": project_path,
        "base_url": config.base_url,
        "truncated": truncated,
        **extra,
    }


def list_pipelines(project) -> dict[str, Any]:
    config, project_path = _configured_for_project(project)
    encoded = urllib.parse.quote(project_path, safe="")
    try:
        payload, next_page = _get_json(
            config,
            f"/api/v4/projects/{encoded}/pipelines",
            {
                "per_page": str(config.page_size),
                "page": "1",
                "order_by": "updated_at",
                "sort": "desc",
            },
        )
    except GitLabRequestError as exc:
        _raise_request_error(exc)
    if not isinstance(payload, list):
        _raise_request_error(GitLabRequestError("invalid_response"))

    summaries = [
        summary
        for raw in payload[: config.page_size]
        if isinstance(raw, dict)
        and (summary := _pipeline_summary(config, project_path, raw)) is not None
    ]
    summaries = summaries[:MAX_PIPELINES]
    _enrich_pipelines(config, project_path, summaries)
    return _envelope(
        config,
        project_path,
        truncated=bool(next_page),
        results=summaries,
    )


def get_pipeline(project, pipeline_id: int) -> dict[str, Any]:
    config, project_path = _configured_for_project(project)
    if pipeline_id <= 0:
        raise GitLabError(
            "gitlab_pipeline_not_found",
            "Le pipeline GitLab demandé est introuvable.",
            http_status=404,
        )
    encoded = urllib.parse.quote(project_path, safe="")
    try:
        detail, _ = _get_json(
            config,
            f"/api/v4/projects/{encoded}/pipelines/{pipeline_id}",
        )
        if not isinstance(detail, dict):
            raise GitLabRequestError("invalid_response")
        pipeline = _pipeline_summary(config, project_path, detail, detail=detail)
        if pipeline is None:
            raise GitLabRequestError("invalid_response")
        jobs_raw, truncated = _fetch_bounded_list(
            config,
            f"/api/v4/projects/{encoded}/pipelines/{pipeline_id}/jobs",
            query={},
            page_size=MAX_JOBS_PAGE_SIZE,
            max_items=MAX_JOBS,
            max_pages=config.max_pages,
        )
    except GitLabRequestError as exc:
        _raise_request_error(
            exc,
            not_found_code="gitlab_pipeline_not_found",
            not_found_message="Le pipeline GitLab demandé est introuvable.",
        )

    jobs = [job for raw in jobs_raw if (job := _job_summary(config, project_path, raw)) is not None]
    stages: list[str] = []
    for job in jobs:
        if job["stage"] not in stages:
            stages.append(job["stage"])
    return _envelope(
        config,
        project_path,
        truncated=truncated,
        pipeline=pipeline,
        stages=stages,
        jobs=jobs,
    )


def _deployment_summary(
    config: GitLabConfig,
    project_path: str,
    raw: dict[str, Any],
    *,
    environment_name: str = "",
) -> dict[str, Any] | None:
    deployment_id = _positive_int(raw.get("id"))
    if deployment_id is None:
        return None
    environment = raw.get("environment")
    resolved_environment = environment_name
    if isinstance(environment, dict):
        resolved_environment = _bounded_str(environment.get("name"), 255) or resolved_environment
    deployable = raw.get("deployable")
    job = None
    if isinstance(deployable, dict) and deployable.get("type") == "Job":
        deployable_id = _positive_int(deployable.get("id"))
        if deployable_id is not None:
            job = {
                "id": deployable_id,
                "name": _bounded_str(deployable.get("name"), 200) or f"Job {deployable_id}",
                "link": f"{_project_web_url(config, project_path)}/-/jobs/{deployable_id}",
            }
    return {
        "id": deployment_id,
        "iid": _positive_int(raw.get("iid")),
        "status": _bounded_str(raw.get("status"), 40) or "unknown",
        "ref": _bounded_str(raw.get("ref"), 255),
        "commit_sha": _bounded_str(raw.get("sha"), 64),
        "environment": resolved_environment,
        "created_at": _bounded_str(raw.get("created_at"), 40) or None,
        "updated_at": _bounded_str(raw.get("updated_at"), 40) or None,
        "finished_at": _bounded_str(raw.get("finished_at"), 40) or None,
        "job": job,
        "link": f"{_project_web_url(config, project_path)}/-/deployments/{deployment_id}",
    }


def list_environments(project) -> dict[str, Any]:
    config, project_path = _configured_for_project(project)
    encoded = urllib.parse.quote(project_path, safe="")
    try:
        raw_items, truncated = _fetch_bounded_list(
            config,
            f"/api/v4/projects/{encoded}/environments",
            query={},
            page_size=50,
            max_items=MAX_ENVIRONMENTS,
            max_pages=config.max_pages,
        )
    except GitLabRequestError as exc:
        _raise_request_error(exc)

    results = []
    for raw in raw_items:
        environment_id = _positive_int(raw.get("id"))
        if environment_id is None:
            continue
        name = _bounded_str(raw.get("name"), 255)
        last_deployment = raw.get("last_deployment")
        results.append(
            {
                "id": environment_id,
                "name": name,
                "state": _bounded_str(raw.get("state"), 40) or "unknown",
                "link": f"{_project_web_url(config, project_path)}/-/environments/{environment_id}",
                "last_deployment": (
                    _deployment_summary(config, project_path, last_deployment)
                    if isinstance(last_deployment, dict)
                    else None
                ),
            }
        )
    return _envelope(config, project_path, truncated=truncated, results=results)


def list_deployments(project) -> dict[str, Any]:
    config, project_path = _configured_for_project(project)
    encoded = urllib.parse.quote(project_path, safe="")
    try:
        raw_items, truncated = _fetch_bounded_list(
            config,
            f"/api/v4/projects/{encoded}/deployments",
            query={"order_by": "created_at", "sort": "desc"},
            page_size=50,
            max_items=MAX_DEPLOYMENTS,
            max_pages=config.max_pages,
        )
    except GitLabRequestError as exc:
        _raise_request_error(exc)

    results = [
        deployment
        for raw in raw_items
        if (deployment := _deployment_summary(config, project_path, raw)) is not None
    ]
    return _envelope(config, project_path, truncated=truncated, results=results)
