"""Validation des URL Git : HTTPS public uniquement, sans SSRF connue."""

from __future__ import annotations

import ipaddress
import queue
import re
import socket
import threading
from urllib.parse import urlsplit

from django.conf import settings

from projects.services.exceptions import ImportRejected
from projects.services.naming import sanitize_project_name

_ALLOWED_PORT = 443
_MAX_URL_LENGTH = 2048
_URL_CONTROL = re.compile(r"[\x00-\x20\x7f]")
_BLOCKED_HOST_SUFFIXES = (
    ".home.arpa",
    ".internal",
    ".lan",
    ".local",
    ".localhost",
)


def _is_public_ip(value: str) -> bool:
    try:
        address = ipaddress.ip_address(value)
    except ValueError:
        return False
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    return bool(
        address.is_global
        and not address.is_private
        and not address.is_loopback
        and not address.is_link_local
        and not address.is_multicast
        and not address.is_reserved
        and not address.is_unspecified
    )


def _validate_host(host: str) -> str:
    normalized = host.rstrip(".").lower()
    if not normalized:
        raise ImportRejected("Le nom d'hôte du dépôt est invalide.")
    try:
        address = ipaddress.ip_address(normalized)
    except ValueError:
        address = None
    if address is not None:
        if not _is_public_ip(normalized):
            raise ImportRejected("L'URL du dépôt pointe vers une adresse réseau non publique.")
        return normalized
    try:
        ascii_host = normalized.encode("idna").decode("ascii")
    except UnicodeError as exc:
        raise ImportRejected("Le nom d'hôte du dépôt est invalide.") from exc
    if "." not in ascii_host:
        raise ImportRejected("Le dépôt doit être hébergé sur un domaine public.")
    if any(
        ascii_host == suffix.lstrip(".") or ascii_host.endswith(suffix)
        for suffix in _BLOCKED_HOST_SUFFIXES
    ):
        raise ImportRejected("Le dépôt doit être hébergé sur un domaine public.")
    return ascii_host


def validate_git_url(url: str) -> str:
    if not isinstance(url, str):
        raise ImportRejected("L'URL du dépôt est invalide.")
    value = url.strip()
    if not value or len(value) > _MAX_URL_LENGTH:
        raise ImportRejected("L'URL du dépôt est invalide ou trop longue.")
    if _URL_CONTROL.search(value):
        raise ImportRejected("L'URL du dépôt contient des caractères interdits.")
    try:
        parsed = urlsplit(value)
        port = parsed.port
        host = parsed.hostname
    except ValueError as exc:
        raise ImportRejected("L'URL du dépôt est invalide.") from exc
    if parsed.scheme.lower() != "https":
        raise ImportRejected("Seules les URL HTTPS sont acceptées pour importer un dépôt.")
    if "@" in parsed.netloc or parsed.username is not None or parsed.password is not None:
        raise ImportRejected("Les identifiants intégrés à l'URL sont interdits.")
    if port not in (None, _ALLOWED_PORT):
        raise ImportRejected("Seul le port 443 est autorisé pour importer un dépôt.")
    if parsed.query or parsed.fragment:
        raise ImportRejected("L'URL du dépôt ne doit contenir ni requête ni fragment.")
    if not host:
        raise ImportRejected("L'URL du dépôt est invalide.")
    if not parsed.path or parsed.path == "/":
        raise ImportRejected("L'URL doit désigner un dépôt.")
    ascii_host = _validate_host(host)
    host_part = f"[{ascii_host}]" if ":" in ascii_host else ascii_host
    return f"https://{host_part}{parsed.path}"


def repository_name(url: str) -> str:
    path = urlsplit(url).path.rstrip("/")
    name = path.rsplit("/", 1)[-1] if path else ""
    if name.lower().endswith(".git"):
        name = name[:-4]
    return sanitize_project_name(name, "Dépôt Git")


def _resolve_host(host: str) -> set[str]:
    result: queue.Queue[tuple[str, object]] = queue.Queue(maxsize=1)

    def worker() -> None:
        try:
            infos = socket.getaddrinfo(host, _ALLOWED_PORT, type=socket.SOCK_STREAM)
            result.put(("ok", {info[4][0] for info in infos}))
        except Exception as exc:  # noqa: BLE001 - converti en message utilisateur
            result.put(("error", exc))

    thread = threading.Thread(target=worker, name="git-dns", daemon=True)
    thread.start()
    try:
        kind, payload = result.get(timeout=settings.GIT_DNS_TIMEOUT_SECONDS)
    except queue.Empty as exc:
        raise ImportRejected("La résolution DNS du dépôt a expiré.") from exc
    if kind == "error" or not payload:
        raise ImportRejected("Le domaine du dépôt est introuvable.")
    addresses = {str(item) for item in payload}
    if not addresses:
        raise ImportRejected("Le domaine du dépôt est introuvable.")
    if any(not _is_public_ip(address) for address in addresses):
        raise ImportRejected("L'URL du dépôt pointe vers une adresse réseau non publique.")
    return addresses


def ensure_public_git_host(url: str) -> set[str]:
    host = urlsplit(url).hostname
    if not host:
        raise ImportRejected("L'URL du dépôt est invalide.")
    return _resolve_host(host)
