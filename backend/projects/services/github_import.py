"""Secure GitHub zipball importer with fixed hosts and bounded responses."""

from __future__ import annotations

import re
from urllib.parse import quote, urlsplit

import requests
from django.conf import settings

from projects.models import Project
from projects.services.exceptions import ImportRejected
from projects.services.naming import sanitize_project_name
from projects.services.project_service import create_project_with_files
from projects.services.zip_import import parse_zip_archive

OWNER_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
REPO_RE = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
REF_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,254}$")


def parse_github_url(value: str) -> tuple[str, str, str]:
    if not isinstance(value, str) or len(value) > 300:
        raise ImportRejected(
            "Saisissez une URL GitHub valide au format https://github.com/owner/repo."
        )
    try:
        parsed = urlsplit(value.strip())
        port = parsed.port
    except ValueError as exc:
        raise ImportRejected("L'URL GitHub est invalide.") from exc
    if (
        parsed.scheme != "https"
        or parsed.hostname != "github.com"
        or port not in (None, 443)
        or parsed.username
        or parsed.password
        or parsed.query
        or parsed.fragment
    ):
        raise ImportRejected("Seules les URL https://github.com/owner/repo sont acceptées.")
    parts = parsed.path.strip("/").split("/")
    if len(parts) != 2:
        raise ImportRejected("L'URL doit contenir uniquement un propriétaire et un dépôt GitHub.")
    owner, repo = parts
    if repo.endswith(".git"):
        repo = repo[:-4]
    if not OWNER_RE.fullmatch(owner) or not REPO_RE.fullmatch(repo) or repo in {".", ".."}:
        raise ImportRejected(
            "Le nom du propriétaire ou du dépôt contient des caractères interdits."
        )
    return owner, repo, f"https://github.com/{owner}/{repo}"


def validate_ref(ref: str) -> str:
    value = (ref or "").strip()
    components = value.split("/")
    if value and (
        not REF_RE.fullmatch(value)
        or ".." in value
        or "//" in value
        or value.endswith(("/", ".", ".lock"))
        or any(item.startswith(".") for item in components)
    ):
        raise ImportRejected("Le nom de branche contient des caractères interdits.")
    return value


def download_github_archive(owner: str, repo: str, ref: str, token: str = "") -> bytes:
    branch = quote(ref, safe="/-._") if ref else "HEAD"
    url = (
        f"https://api.github.com/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"
        f"/zipball/{branch}"
    )
    headers = {
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "CodePulseAI",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        response = requests.get(
            url,
            headers=headers,
            timeout=settings.GITHUB_IMPORT_TIMEOUT_SECONDS,
            stream=True,
            allow_redirects=False,
        )
        if response.status_code in (301, 302, 303, 307, 308):
            target = urlsplit(response.headers.get("Location", ""))
            if (
                target.scheme != "https"
                or target.hostname not in {"codeload.github.com", "api.github.com"}
                or target.port not in (None, 443)
            ):
                raise ImportRejected("GitHub a renvoyé une redirection vers un hôte non autorisé.")
            response = requests.get(
                response.headers["Location"],
                headers=headers,
                timeout=settings.GITHUB_IMPORT_TIMEOUT_SECONDS,
                stream=True,
                allow_redirects=False,
            )
        if response.status_code == 404:
            raise ImportRejected("Dépôt introuvable ou accès privé non autorisé.")
        if response.status_code == 403:
            raise ImportRejected(
                "GitHub a limité ou refusé l'accès. Réessayez plus tard ou autorisez l'accès privé."
            )
        if response.status_code != 200:
            raise ImportRejected("GitHub n'a pas pu fournir l'archive du dépôt.")
        body = bytearray()
        for chunk in response.iter_content(64 * 1024):
            body.extend(chunk)
            if len(body) > settings.GITHUB_ARCHIVE_MAX_BYTES:
                raise ImportRejected("L'archive GitHub dépasse la taille maximale autorisée.")
        return bytes(body)
    except requests.Timeout as exc:
        raise ImportRejected("Le téléchargement depuis GitHub a expiré.") from exc
    except requests.RequestException as exc:
        raise ImportRejected("GitHub est temporairement injoignable.") from exc


def import_github_project(
    *, owner_user, url: str, ref: str = "", name: str = "", description: str = "", token: str = ""
) -> Project:
    owner, repo, canonical = parse_github_url(url)
    branch = validate_ref(ref)
    archive = download_github_archive(owner, repo, branch, token)
    files, skipped = parse_zip_archive(archive)
    return create_project_with_files(
        owner_user,
        name=sanitize_project_name(name, repo),
        description=description,
        source_type=Project.SourceType.GITHUB,
        source_url=canonical,
        source_ref=branch,
        source_repository=f"{owner}/{repo}",
        files=files,
        skipped_files_count=skipped,
    )


def collect_github_files(url: str, ref: str = "", token: str = ""):
    owner, repo, canonical = parse_github_url(url)
    branch = validate_ref(ref)
    if not branch:
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "CodePulseAI"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            response = requests.get(
                f"https://api.github.com/repos/{quote(owner, safe='')}/{quote(repo, safe='')}",
                headers=headers,
                timeout=settings.GITHUB_IMPORT_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise ImportRejected("GitHub est temporairement injoignable.") from exc
        if response.status_code == 404:
            raise ImportRejected("Dépôt introuvable ou accès privé non autorisé.")
        if response.status_code == 403:
            raise ImportRejected("GitHub a limité ou refusé l'accès. Réessayez plus tard.")
        if response.status_code != 200:
            raise ImportRejected("GitHub n'a pas pu lire la branche par défaut du dépôt.")
        branch = validate_ref(response.json().get("default_branch", ""))
        if not branch:
            raise ImportRejected("GitHub n'a pas indiqué de branche par défaut.")
    files, skipped = parse_zip_archive(download_github_archive(owner, repo, branch, token))
    return owner, repo, canonical, branch, files, skipped
