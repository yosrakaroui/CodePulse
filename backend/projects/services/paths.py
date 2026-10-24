"""Validation défensive des chemins issus d'archives ou de dépôts distants."""

from __future__ import annotations

import re
import unicodedata

from projects.services.exceptions import UnsafePath

MAX_PATH_LENGTH = 1024
MAX_SEGMENT_LENGTH = 255

_CONTROL_CATEGORIES = frozenset({"Cc", "Cs", "Co", "Cn"})
_BIDI_CONTROLS = re.compile("[\u202a-\u202e\u2066-\u2069]")
_FORBIDDEN_CHARACTERS = frozenset('<>:"|?*\\')
_WINDOWS_DRIVE = re.compile(r"^[A-Za-z]:")

_IGNORED_DIRECTORIES = frozenset(
    {
        ".git",
        ".hg",
        ".idea",
        ".mypy_cache",
        ".next",
        ".nuxt",
        ".pytest_cache",
        ".ruff_cache",
        ".svn",
        ".tox",
        ".venv",
        ".vscode",
        "__pycache__",
        "build",
        "coverage",
        "dist",
        "node_modules",
        "target",
        "venv",
    }
)

_RESERVED_WINDOWS_NAMES = frozenset(
    {
        "aux",
        "con",
        "nul",
        "prn",
        *{f"com{i}" for i in range(1, 10)},
        *{f"lpt{i}" for i in range(1, 10)},
    }
)
_SECRET_FILENAMES = frozenset(
    {
        ".env",
        ".netrc",
        ".npmrc",
        ".pypirc",
        "credentials",
        "id_dsa",
        "id_ecdsa",
        "id_ed25519",
        "id_rsa",
    }
)
_SECRET_SUFFIXES = (".jks", ".key", ".keystore", ".p12", ".pem", ".pfx")


def normalize_path(raw: str) -> str:
    if not isinstance(raw, str) or not raw:
        raise UnsafePath("Un chemin de fichier est vide ou invalide.")
    value = unicodedata.normalize("NFC", raw)
    if len(value) > MAX_PATH_LENGTH:
        raise UnsafePath("Un chemin de fichier dépasse la longueur autorisée.")
    if "\\" in value or _WINDOWS_DRIVE.match(value) or value.startswith("/"):
        raise UnsafePath("Un chemin absolu ou Windows a été détecté dans l'import.")
    if _BIDI_CONTROLS.search(value):
        raise UnsafePath("Un chemin contient des caractères de contrôle bidirectionnels.")
    for character in value:
        if character in _FORBIDDEN_CHARACTERS:
            raise UnsafePath("Un chemin contient des caractères interdits.")
        if unicodedata.category(character) in _CONTROL_CATEGORIES:
            raise UnsafePath("Un chemin contient des caractères de contrôle.")

    segments = value.split("/")
    for segment in segments:
        if segment in {"", ".", ".."}:
            raise UnsafePath("Un chemin relatif dangereux a été détecté dans l'import.")
        if segment != segment.strip() or segment.endswith("."):
            raise UnsafePath("Un chemin contient un segment ambigu.")
        if len(segment) > MAX_SEGMENT_LENGTH:
            raise UnsafePath("Un segment de chemin dépasse la longueur autorisée.")
        if segment.split(".", 1)[0].lower() in _RESERVED_WINDOWS_NAMES:
            raise UnsafePath("Un chemin utilise un nom réservé par Windows.")
    return "/".join(segments)


def is_ignored_path(path: str) -> bool:
    return any(segment.lower() in _IGNORED_DIRECTORIES for segment in path.split("/"))


def is_secret_path(path: str) -> bool:
    name = path.rsplit("/", 1)[-1].lower()
    if name in _SECRET_FILENAMES or name.startswith(".env."):
        return True
    return name.endswith(_SECRET_SUFFIXES)
