"""Clonage Git bare et collecte des fichiers, sans checkout ni exécution de code."""

from __future__ import annotations

import contextlib
import io
import os
import re
import shutil
import signal
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from django.conf import settings

from projects.services.exceptions import GitImportError, ImportRejected, UnsafePath
from projects.services.git_url import ensure_public_git_host, validate_git_url
from projects.services.languages import detect_language
from projects.services.paths import is_ignored_path, is_secret_path, normalize_path
from projects.services.payloads import ImportedFile
from projects.services.project_service import file_digest

_LOCAL_GIT_TIMEOUT_SECONDS = 60
_LS_TREE_MAX_BYTES = 4 * 1024 * 1024
_OBJECT_ID = re.compile(r"^[0-9a-f]{40,64}$")
_LFS_POINTER_PREFIX = "version https://git-lfs.github.com/spec/v1\n"


@dataclass(frozen=True, slots=True)
class _Candidate:
    object_id: str
    path: str
    language: str
    size: int


def _git_binary() -> str:
    binary = shutil.which("git")
    if binary is None:
        raise GitImportError("Git n'est pas disponible sur le serveur.")
    return binary


def _file_size_preexec(limit: int | None):
    if limit is None:
        return None
    try:
        import resource
    except ImportError:
        return None

    def apply_limit() -> None:
        resource.setrlimit(resource.RLIMIT_FSIZE, (limit, limit))

    return apply_limit


def _git_environment(home: Path) -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", "/usr/local/bin:/usr/bin:/bin"),
        "HOME": str(home),
        "TMPDIR": str(home),
        "LANG": "C.UTF-8",
        "LC_ALL": "C.UTF-8",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_ASKPASS": "/bin/false",
        "GIT_ALLOW_PROTOCOL": "https",
        "GIT_PROTOCOL_FROM_USER": "0",
    }


def _terminate_process(process: subprocess.Popen) -> None:
    if process.poll() is None:
        with contextlib.suppress(OSError):
            os.killpg(os.getpgid(process.pid), signal.SIGKILL)
        with contextlib.suppress(OSError):
            process.kill()
    with contextlib.suppress(subprocess.TimeoutExpired):
        process.communicate(timeout=5)


def _run_quiet(
    argv: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: int,
    file_limit: int,
    timeout_message: str,
) -> int:
    try:
        process = subprocess.Popen(
            argv,
            cwd=str(cwd),
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            start_new_session=True,
            preexec_fn=_file_size_preexec(file_limit),
        )
    except OSError as exc:
        raise GitImportError("Git n'est pas disponible sur le serveur.") from exc
    try:
        return process.wait(timeout=timeout)
    except subprocess.TimeoutExpired as exc:
        _terminate_process(process)
        raise GitImportError(timeout_message) from exc


def _run_capture(
    argv: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    timeout: int,
    max_output: int,
    input_bytes: bytes | None = None,
) -> bytes:
    with tempfile.TemporaryFile() as output:
        try:
            process = subprocess.Popen(
                argv,
                cwd=str(cwd),
                env=env,
                stdin=subprocess.PIPE if input_bytes is not None else subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                start_new_session=True,
                preexec_fn=_file_size_preexec(max_output),
            )
        except OSError as exc:
            raise GitImportError("Git n'est pas disponible sur le serveur.") from exc
        try:
            process.communicate(input=input_bytes, timeout=timeout)
        except subprocess.TimeoutExpired as exc:
            _terminate_process(process)
            raise GitImportError("La lecture du dépôt a dépassé le délai autorisé.") from exc
        if process.returncode != 0:
            if process.returncode == -signal.SIGXFSZ:
                raise GitImportError("Le dépôt dépasse la taille maximale autorisée.")
            raise GitImportError("La lecture du dépôt a échoué.")
        output.seek(0)
        data = output.read(max_output + 1)
        if len(data) > max_output:
            raise GitImportError("Le dépôt dépasse la taille maximale autorisée.")
        return data


def clone_command(url: str, destination: Path) -> list[str]:
    return [
        _git_binary(),
        "-c",
        "protocol.allow=never",
        "-c",
        "protocol.https.allow=always",
        "-c",
        "http.followRedirects=false",
        "-c",
        f"core.hooksPath={os.devnull}",
        "-c",
        "core.symlinks=false",
        "-c",
        "core.fsmonitor=false",
        "clone",
        "--depth",
        "1",
        "--single-branch",
        "--no-tags",
        "--bare",
        "--quiet",
        "--",
        url,
        str(destination),
    ]


def _clone_repository(url: str, destination: Path, home: Path) -> None:
    env = _git_environment(home)
    returncode = _run_quiet(
        clone_command(url, destination),
        cwd=home,
        env=env,
        timeout=settings.GIT_CLONE_TIMEOUT_SECONDS,
        file_limit=settings.GIT_CLONE_MAX_BYTES,
        timeout_message="Le clonage du dépôt a dépassé le délai autorisé.",
    )
    if returncode == -signal.SIGXFSZ:
        raise GitImportError("Le dépôt dépasse la taille maximale autorisée.")
    if returncode != 0:
        raise GitImportError(
            "Le dépôt n'a pas pu être cloné. Vérifiez qu'il est public et accessible en HTTPS."
        )
    if not (destination / "HEAD").is_file() or not (destination / "objects").is_dir():
        raise GitImportError("Le dépôt cloné est invalide.")


def _check_repository_size(repository: Path) -> None:
    total = 0
    for root, _directories, filenames in os.walk(repository, followlinks=False):
        for filename in filenames:
            try:
                total += os.lstat(os.path.join(root, filename)).st_size
            except OSError:
                continue
            if total > settings.GIT_CLONE_MAX_BYTES:
                raise GitImportError("Le dépôt dépasse la taille maximale autorisée.")


def _parse_tree_entries(tree_data: bytes) -> tuple[list[_Candidate], int]:
    candidates: list[_Candidate] = []
    skipped = 0
    entry_count = 0
    selected_bytes = 0
    seen: set[str] = set()

    for record in tree_data.split(b"\x00"):
        if not record:
            continue
        entry_count += 1
        if entry_count > settings.GIT_MAX_FILES:
            raise GitImportError("Le dépôt contient trop de fichiers.")
        try:
            metadata, raw_path = record.split(b"\t", 1)
            fields = metadata.split()
            if len(fields) == 3:
                mode, object_type, object_id = fields
                object_size = b"-"
            elif len(fields) == 4:
                mode, object_type, object_id, object_size = fields
            else:
                raise ValueError("nombre de champs inattendu")
        except ValueError as exc:
            raise GitImportError("La structure du dépôt est invalide.") from exc
        if mode not in (b"100644", b"100755") or object_type != b"blob":
            skipped += 1
            continue
        try:
            path = normalize_path(raw_path.decode("utf-8"))
        except (UnicodeDecodeError, UnsafePath):
            skipped += 1
            continue
        if is_ignored_path(path) or is_secret_path(path):
            skipped += 1
            continue
        language = detect_language(path)
        if language is None:
            skipped += 1
            continue
        try:
            size = int(object_size)
        except ValueError:
            skipped += 1
            continue
        if size < 0 or size > settings.MAX_PROJECT_FILE_BYTES:
            skipped += 1
            continue
        try:
            sha = object_id.decode("ascii")
        except UnicodeDecodeError:
            skipped += 1
            continue
        if not _OBJECT_ID.match(sha):
            raise GitImportError("La structure du dépôt est invalide.")
        if path in seen:
            skipped += 1
            continue
        seen.add(path)
        selected_bytes += size
        if selected_bytes > settings.MAX_ZIP_UNCOMPRESSED_BYTES:
            raise GitImportError("Le dépôt dépasse la taille maximale autorisée.")
        candidates.append(_Candidate(object_id=sha, path=path, language=language, size=size))

    return candidates, skipped


def _read_blobs(
    repository: Path,
    home: Path,
    candidates: list[_Candidate],
) -> tuple[list[ImportedFile], int]:
    env = _git_environment(home)
    payload = b"".join(f"{item.object_id}\n".encode("ascii") for item in candidates)
    max_output = settings.MAX_ZIP_UNCOMPRESSED_BYTES + 2 * 1024 * 1024
    blob_data = _run_capture(
        [_git_binary(), "cat-file", "--batch"],
        cwd=repository,
        env=env,
        timeout=_LOCAL_GIT_TIMEOUT_SECONDS,
        max_output=max_output,
        input_bytes=payload,
    )
    stream = io.BytesIO(blob_data)
    files: list[ImportedFile] = []
    skipped = 0

    for candidate in candidates:
        header = stream.readline(256)
        if not header:
            raise GitImportError("La lecture du dépôt a échoué.")
        parts = header.split()
        if len(parts) != 3 or parts[1] != b"blob":
            raise GitImportError("La lecture du dépôt a échoué.")
        try:
            size = int(parts[2])
        except ValueError as exc:
            raise GitImportError("La lecture du dépôt a échoué.") from exc
        if size != candidate.size or size > settings.MAX_PROJECT_FILE_BYTES:
            raise GitImportError("La lecture du dépôt a échoué.")
        raw = stream.read(size)
        if len(raw) != size or stream.read(1) != b"\n":
            raise GitImportError("La lecture du dépôt a échoué.")
        if b"\x00" in raw[:8192]:
            skipped += 1
            continue
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            skipped += 1
            continue
        if text.startswith(_LFS_POINTER_PREFIX):
            skipped += 1
            continue
        files.append(
            ImportedFile(
                path=candidate.path,
                language=candidate.language,
                size=len(raw),
                sha256=file_digest(raw),
                content=text,
            )
        )
    return files, skipped


def _collect_from_repository(repository: Path, home: Path) -> tuple[list[ImportedFile], int]:
    _check_repository_size(repository)
    env = _git_environment(home)
    tree_data = _run_capture(
        [
            _git_binary(),
            "ls-tree",
            "-r",
            "-z",
            "-l",
            "--full-tree",
            "HEAD",
        ],
        cwd=repository,
        env=env,
        timeout=_LOCAL_GIT_TIMEOUT_SECONDS,
        max_output=_LS_TREE_MAX_BYTES,
    )
    candidates, skipped = _parse_tree_entries(tree_data)
    if not candidates:
        raise ImportRejected("Le dépôt ne contient aucun fichier texte supporté.")
    files, unreadable = _read_blobs(repository, home, candidates)
    skipped += unreadable
    if not files:
        raise ImportRejected("Le dépôt ne contient aucun fichier texte supporté.")
    return files, skipped


def collect_git_repository(url: str) -> tuple[list[ImportedFile], int]:
    safe_url = validate_git_url(url)
    ensure_public_git_host(safe_url)
    with tempfile.TemporaryDirectory(prefix="codepulse-git-") as temporary:
        workdir = Path(temporary)
        home = workdir / "home"
        home.mkdir(mode=0o700)
        repository = workdir / "repo.git"
        _clone_repository(safe_url, repository, home)
        return _collect_from_repository(repository, home)
