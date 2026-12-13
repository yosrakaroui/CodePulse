"""Accès en lecture seule aux workflows GitHub Actions d'un dépôt importé."""

from __future__ import annotations

import json
import logging
import re
import ssl
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any

from django.conf import settings

logger = logging.getLogger("codepulse.integrations.github")
MAX_RESPONSE_BYTES = 2 * 1024 * 1024
REPOSITORY_PART = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")


class GitHubActionsError(Exception):
    def __init__(self, code: str, message: str, status: int = 503):
        super().__init__(message)
        self.code = code
        self.message = message
        self.http_status = status


@dataclass(frozen=True, slots=True)
class GitHubRepository:
    owner: str
    name: str


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def repository_for_project(project) -> GitHubRepository:
    raw = str(project.source_url or "").strip()
    try:
        parts = urllib.parse.urlsplit(raw)
    except ValueError as exc:
        raise GitHubActionsError(
            "github_repository_invalid", "L'URL GitHub du projet est invalide.", 400
        ) from exc
    path = parts.path.strip("/")
    segments = path.split("/") if path else []
    if (
        parts.scheme != "https"
        or (parts.hostname or "").lower() != "github.com"
        or parts.username
        or parts.password
        or parts.query
        or parts.fragment
        or len(segments) != 2
    ):
        raise GitHubActionsError(
            "github_repository_missing",
            "Ce projet n'a pas été importé depuis un dépôt GitHub public ou accessible.",
            400,
        )
    owner, name = segments
    if name.lower().endswith(".git"):
        name = name[:-4]
    if not REPOSITORY_PART.fullmatch(owner) or not REPOSITORY_PART.fullmatch(name):
        raise GitHubActionsError(
            "github_repository_invalid", "L'URL GitHub du projet est invalide.", 400
        )
    return GitHubRepository(owner, name)


def _request(path: str) -> Any:
    if not bool(settings.GITHUB_ACTIONS_ENABLED):
        raise GitHubActionsError(
            "github_actions_disabled", "L'intégration GitHub Actions est désactivée."
        )
    request = urllib.request.Request(
        f"https://api.github.com{path}",
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "CodePulse-AI",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        method="GET",
    )
    token = str(settings.GITHUB_TOKEN or "").strip()
    if token:
        request.add_header("Authorization", f"Bearer {token}")
    try:
        opener = urllib.request.build_opener(
            _NoRedirectHandler(),
            urllib.request.HTTPSHandler(context=ssl.create_default_context()),
        )
        with opener.open(request, timeout=10) as response:
            body = response.read(MAX_RESPONSE_BYTES + 1)
    except urllib.error.HTTPError as exc:
        reason, message, status = {
            401: ("github_authentication_failed", "GitHub a refusé le jeton configuré.", 502),
            403: ("github_rate_limited", "GitHub a limité l'accès API ou refusé ses droits.", 503),
            404: (
                "github_repository_not_found",
                "Le dépôt ou le workflow GitHub est introuvable.",
                404,
            ),
        }.get(exc.code, ("github_api_error", "GitHub a renvoyé une erreur API.", 502))
        raise GitHubActionsError(reason, message, status) from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        logger.warning("GitHub Actions inaccessible (%s)", type(exc).__name__)
        raise GitHubActionsError(
            "github_unavailable", "L'API GitHub est momentanément inaccessible."
        ) from exc
    if len(body) > MAX_RESPONSE_BYTES:
        raise GitHubActionsError(
            "github_response_too_large", "La réponse de GitHub dépasse la limite autorisée.", 502
        )
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise GitHubActionsError(
            "github_invalid_response", "GitHub a renvoyé une réponse invalide.", 502
        ) from exc


def status_payload() -> dict[str, Any]:
    enabled = bool(settings.GITHUB_ACTIONS_ENABLED)
    return {
        "enabled": enabled,
        "configured": enabled,
        "reason": "" if enabled else "disabled",
        "message": ""
        if enabled
        else "Activez GITHUB_ACTIONS_ENABLED pour consulter les workflows.",
        "token_configured": bool(str(settings.GITHUB_TOKEN or "").strip()),
        "read_only": True,
    }


def list_workflows(project) -> dict[str, Any]:
    repo = repository_for_project(project)
    data = _request(
        f"/repos/{urllib.parse.quote(repo.owner)}/{urllib.parse.quote(repo.name)}/actions/runs?per_page=20"
    )
    if not isinstance(data, dict) or not isinstance(data.get("workflow_runs"), list):
        raise GitHubActionsError(
            "github_invalid_response", "La liste des workflows reçue est invalide.", 502
        )
    results = []
    for run in data["workflow_runs"][:20]:
        if not isinstance(run, dict):
            continue
        try:
            run_id = int(run["id"])
        except (KeyError, TypeError, ValueError):
            continue
        results.append(
            {
                "id": run_id,
                "name": str(run.get("name") or "Workflow"),
                "status": str(run.get("status") or "unknown"),
                "conclusion": str(run.get("conclusion") or ""),
                "branch": str(run.get("head_branch") or ""),
                "commit_sha": str(run.get("head_sha") or ""),
                "run_number": int(run.get("run_number") or 0),
                "created_at": run.get("created_at"),
                "updated_at": run.get("updated_at"),
                "link": str(run.get("html_url") or ""),
            }
        )
    return {"read_only": True, "repository": f"{repo.owner}/{repo.name}", "results": results}


def get_workflow_run(project, run_id: int) -> dict[str, Any]:
    if run_id <= 0:
        raise GitHubActionsError(
            "github_workflow_invalid", "L'identifiant du workflow est invalide.", 400
        )
    repo = repository_for_project(project)
    prefix = (
        f"/repos/{urllib.parse.quote(repo.owner)}/{urllib.parse.quote(repo.name)}/"
        f"actions/runs/{run_id}"
    )
    run = _request(prefix)
    jobs_response = _request(f"{prefix}/jobs?per_page=100")
    if not isinstance(run, dict) or not isinstance(jobs_response, dict):
        raise GitHubActionsError(
            "github_invalid_response", "Le détail du workflow reçu est invalide.", 502
        )
    jobs = [
        {
            "id": int(job.get("id") or 0),
            "name": str(job.get("name") or "Job"),
            "status": str(job.get("status") or "unknown"),
            "conclusion": str(job.get("conclusion") or ""),
            "started_at": job.get("started_at"),
            "completed_at": job.get("completed_at"),
            "link": str(job.get("html_url") or ""),
        }
        for job in jobs_response.get("jobs", [])[:100]
        if isinstance(job, dict)
    ]
    return {"read_only": True, "workflow": run, "jobs": jobs}


def list_github_deployments(project) -> dict[str, Any]:
    """Retourne les cinq derniers déploiements GitHub et leur dernier statut."""
    repo = repository_for_project(project)
    owner = urllib.parse.quote(repo.owner)
    name = urllib.parse.quote(repo.name)
    deployments = _request(f"/repos/{owner}/{name}/deployments?per_page=5")
    if not isinstance(deployments, list):
        raise GitHubActionsError(
            "github_invalid_response", "La liste des déploiements reçue est invalide.", 502
        )
    results = []
    for deployment in deployments[:5]:
        if not isinstance(deployment, dict):
            continue
        try:
            deployment_id = int(deployment["id"])
        except (KeyError, TypeError, ValueError):
            continue
        statuses = _request(
            f"/repos/{owner}/{name}/deployments/{deployment_id}/statuses?per_page=1"
        )
        if not isinstance(statuses, list):
            raise GitHubActionsError(
                "github_invalid_response", "Le statut d'un déploiement reçu est invalide.", 502
            )
        latest_status = statuses[0] if statuses and isinstance(statuses[0], dict) else {}
        environment = str(deployment.get("environment") or "")
        results.append(
            {
                "id": deployment_id,
                "environment": environment,
                "status": str(latest_status.get("state") or "unknown"),
                "ref": str(deployment.get("ref") or ""),
                "commit_sha": str(deployment.get("sha") or ""),
                "created_at": deployment.get("created_at"),
                "updated_at": latest_status.get("updated_at") or deployment.get("updated_at"),
                "description": str(latest_status.get("description") or ""),
                "link": (
                    f"https://github.com/{repo.owner}/{repo.name}/deployments/"
                    f"{urllib.parse.quote(environment, safe='')}"
                ),
            }
        )
    return {"read_only": True, "repository": f"{repo.owner}/{repo.name}", "results": results}
