from __future__ import annotations

import io
import tarfile
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from django.conf import settings

from projects.selectors.projects import files_for_project
from testing.services.exceptions import SourcePackagingError

EXCLUDED_DIRS = {
    ".git",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".tox",
}
SENSITIVE_NAMES = {
    ".env",
    ".npmrc",
    ".pypirc",
    ".netrc",
    ".git-credentials",
    ".htpasswd",
    "credentials.json",
    "secrets.json",
    "secrets.yaml",
    "secrets.yml",
    "id_rsa",
    "id_dsa",
    "id_ecdsa",
    "id_ed25519",
}
SENSITIVE_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".keystore", ".jks")
SENSITIVE_PREFIXES = (".env.",)
SENSITIVE_PREFIX_ALLOWLIST = {".env.example"}
SENSITIVE_PATH_PARTS = {".ssh", ".gnupg", ".aws"}
ANALYZER_CONFIG_NAMES = {
    "package.json",
    "sonar-project.properties",
    ".semgrep.yml",
    ".semgrep.yaml",
    ".semgrepignore",
    ".eslintignore",
}
ANALYZER_CONFIG_PREFIXES = (".semgrep", ".eslintrc", "eslint.config.")


@dataclass(frozen=True, slots=True)
class SourceArchive:
    data: bytes
    files: int
    bytes_count: int
    sensitive_excluded: int
    vcs_excluded: int
    warnings: tuple[str, ...] = field(default_factory=tuple)
    analyzer_configs_excluded: int = 0


def _normalized_path(raw: str) -> PurePosixPath | None:
    if not raw or "\x00" in raw:
        return None
    path = PurePosixPath(raw.replace("\\", "/"))
    if path.is_absolute() or any(part in ("", ".", "..") for part in path.parts):
        return None
    return path


def _is_sensitive(path: PurePosixPath) -> bool:
    name = path.name.lower()
    if name in SENSITIVE_NAMES:
        return True
    if name in SENSITIVE_PREFIX_ALLOWLIST:
        return False
    if name.startswith(SENSITIVE_PREFIXES):
        return True
    if name.endswith(SENSITIVE_SUFFIXES):
        return True
    return any(part.lower() in SENSITIVE_PATH_PARTS for part in path.parts[:-1])


def _is_excluded_dir(path: PurePosixPath) -> bool:
    return any(part.lower() in EXCLUDED_DIRS for part in path.parts[:-1])


def is_analyzer_config(path: PurePosixPath | str) -> bool:
    name = PurePosixPath(str(path).replace("\\", "/")).name.lower()
    if name in ANALYZER_CONFIG_NAMES:
        return True
    return name.startswith(ANALYZER_CONFIG_PREFIXES)


def _archive_rows(
    rows,
    *,
    exclude_analyzer_configs: bool = False,
) -> SourceArchive:
    max_files = max(1, settings.SANDBOX_MAX_SOURCE_FILES)
    max_bytes = max(1024, settings.SANDBOX_MAX_SOURCE_BYTES)
    buffer = io.BytesIO()
    included = 0
    total_bytes = 0
    sensitive_excluded = 0
    vcs_excluded = 0
    invalid_excluded = 0
    analyzer_configs_excluded = 0

    with tarfile.open(
        fileobj=buffer,
        mode="w",
        format=tarfile.PAX_FORMAT,
    ) as archive:
        for raw_path, content in rows:
            path = _normalized_path(raw_path)
            if path is None:
                invalid_excluded += 1
                continue
            if _is_excluded_dir(path):
                vcs_excluded += 1
                continue
            if exclude_analyzer_configs and is_analyzer_config(path):
                analyzer_configs_excluded += 1
                continue
            if _is_sensitive(path):
                sensitive_excluded += 1
                continue

            try:
                encoded = content.encode("utf-8")
            except UnicodeEncodeError as exc:
                raise SourcePackagingError(
                    "Un fichier du projet ne peut pas être encodé en UTF-8.",
                    code="source_encoding_error",
                ) from exc

            included += 1
            total_bytes += len(encoded)
            if included > max_files:
                raise SourcePackagingError(
                    f"Le projet contient trop de fichiers pour la sandbox (maximum {max_files}).",
                    code="project_too_large",
                )
            if total_bytes > max_bytes:
                raise SourcePackagingError(
                    "Le projet dépasse la taille maximale autorisée pour la sandbox.",
                    code="project_too_large",
                )

            info = tarfile.TarInfo(name=str(path))
            info.size = len(encoded)
            info.mode = 0o644
            info.mtime = 0
            info.uid = 1000
            info.gid = 1000
            info.uname = ""
            info.gname = ""
            archive.addfile(info, io.BytesIO(encoded))

    if included == 0:
        raise SourcePackagingError(
            "Aucun fichier utilisable n'a été trouvé pour la sandbox.",
            code="project_empty",
        )

    warnings: list[str] = []
    if sensitive_excluded:
        warnings.append(
            f"{sensitive_excluded} fichier(s) potentiellement sensible(s) exclu(s) de la sandbox."
        )
    if invalid_excluded:
        warnings.append(f"{invalid_excluded} chemin(s) invalide(s) ignoré(s).")
    if analyzer_configs_excluded:
        warnings.append(
            f"{analyzer_configs_excluded} configuration(s) d'analyseur du projet "
            "exclue(s) de l'archive."
        )

    return SourceArchive(
        data=buffer.getvalue(),
        files=included,
        bytes_count=total_bytes,
        sensitive_excluded=sensitive_excluded,
        vcs_excluded=vcs_excluded,
        warnings=tuple(warnings),
        analyzer_configs_excluded=analyzer_configs_excluded,
    )


def build_archive_from_sources(
    sources,
    *,
    exclude_analyzer_configs: bool = False,
) -> SourceArchive:
    rows = [(source.path, source.content) for source in sources]
    return _archive_rows(rows, exclude_analyzer_configs=exclude_analyzer_configs)


def build_source_archive(project, *, exclude_analyzer_configs: bool = False) -> SourceArchive:
    rows = (
        files_for_project(project)
        .order_by("path")
        .values_list("path", "content")
        .iterator(chunk_size=100)
    )
    # Ferme le curseur serveur même si une erreur interrompt l'itération.
    with closing(rows):
        return _archive_rows(
            rows,
            exclude_analyzer_configs=exclude_analyzer_configs,
        )
