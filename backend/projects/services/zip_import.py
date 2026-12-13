"""Import d'archives ZIP sans extraction sur disque ni exécution de contenu."""

from __future__ import annotations

import io
import stat
import zipfile

from django.conf import settings

from projects.models import Project
from projects.services.exceptions import ImportRejected
from projects.services.languages import detect_language
from projects.services.naming import sanitize_project_name
from projects.services.paths import is_ignored_path, is_secret_path, normalize_path
from projects.services.payloads import ImportedFile
from projects.services.project_service import (
    create_project_with_files,
    file_digest,
    project_name_from_archive,
)

_ALLOWED_METHODS = {
    zipfile.ZIP_STORED,
    zipfile.ZIP_DEFLATED,
    zipfile.ZIP_BZIP2,
    zipfile.ZIP_LZMA,
}
_ENCRYPTED_FLAGS = 0x1 | 0x40
_LFS_POINTER_PREFIX = "version https://git-lfs.github.com/spec/v1\n"


def read_upload_limited(upload) -> bytes:
    limit = settings.MAX_ZIP_UPLOAD_BYTES
    declared_size = getattr(upload, "size", None)
    if isinstance(declared_size, int) and declared_size > limit:
        raise ImportRejected("L'archive dépasse la taille maximale autorisée.")
    chunks: list[bytes] = []
    total = 0
    try:
        for chunk in upload.chunks():
            total += len(chunk)
            if total > limit:
                raise ImportRejected("L'archive dépasse la taille maximale autorisée.")
            chunks.append(chunk)
    except OSError as exc:
        raise ImportRejected("Le fichier n'a pas pu être lu.") from exc
    if total == 0:
        raise ImportRejected("Le fichier ZIP est vide.")
    return b"".join(chunks)


def _check_entry(info: zipfile.ZipInfo) -> None:
    if info.flag_bits & _ENCRYPTED_FLAGS:
        raise ImportRejected("Les archives ZIP chiffrées ne sont pas prises en charge.")
    if info.compress_type not in _ALLOWED_METHODS:
        raise ImportRejected("L'archive utilise une méthode de compression non prise en charge.")
    mode = info.external_attr >> 16
    file_type = stat.S_IFMT(mode)
    if file_type == stat.S_IFLNK:
        raise ImportRejected("Les liens symboliques sont interdits dans une archive importée.")
    if file_type not in (0, stat.S_IFREG):
        raise ImportRejected("L'archive contient un type de fichier spécial non autorisé.")


def _decode_entry(archive: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes | None:
    try:
        with archive.open(info) as handle:
            raw = handle.read(settings.MAX_PROJECT_FILE_BYTES + 1)
    except (OSError, RuntimeError, NotImplementedError, zipfile.BadZipFile) as exc:
        raise ImportRejected("L'archive contient une entrée illisible ou corrompue.") from exc
    if len(raw) > settings.MAX_PROJECT_FILE_BYTES:
        return None
    if len(raw) != info.file_size:
        raise ImportRejected("L'archive contient une entrée dont la taille est incohérente.")
    return raw


def parse_zip_archive(archive_bytes: bytes) -> tuple[list[ImportedFile], int]:
    try:
        archive = zipfile.ZipFile(io.BytesIO(archive_bytes))
    except (OSError, zipfile.BadZipFile) as exc:
        raise ImportRejected("Le fichier n'est pas une archive ZIP valide.") from exc

    with archive:
        infos = archive.infolist()
        if len(infos) > min(settings.MAX_SOURCE_FILES, settings.MAX_ZIP_FILES):
            raise ImportRejected("L'archive contient trop d'entrées.")
        total_uncompressed = 0
        total_compressed = 0
        candidates: list[tuple[zipfile.ZipInfo, str, str]] = []
        seen: set[str] = set()
        skipped = 0

        for info in infos:
            if info.is_dir():
                continue
            _check_entry(info)
            total_uncompressed += info.file_size
            total_compressed += info.compress_size
            if total_uncompressed > min(
                settings.MAX_SOURCE_BYTES, settings.MAX_ZIP_UNCOMPRESSED_BYTES
            ):
                raise ImportRejected("Le contenu décompressé de l'archive dépasse la limite.")
            path = normalize_path(info.filename)
            if path in seen:
                raise ImportRejected("L'archive contient des chemins dupliqués.")
            seen.add(path)

            if info.file_size > settings.MAX_PROJECT_FILE_BYTES:
                skipped += 1
                continue
            if is_ignored_path(path) or is_secret_path(path):
                skipped += 1
                continue
            language = detect_language(path)
            if language is None:
                skipped += 1
                continue
            candidates.append((info, path, language))

        ratio = settings.MAX_ZIP_COMPRESSION_RATIO
        if total_uncompressed > max(total_compressed, 1) * ratio:
            raise ImportRejected("Le taux de compression de l'archive est suspect.")

        files: list[ImportedFile] = []
        for info, path, language in candidates:
            raw = _decode_entry(archive, info)
            if raw is None:
                skipped += 1
                continue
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
                    path=path,
                    language=language,
                    size=len(raw),
                    sha256=file_digest(raw),
                    content=text,
                )
            )

    if not files:
        raise ImportRejected("L'archive ne contient aucun fichier texte supporté.")
    return files, skipped


def import_zip(*, owner, upload, name: str = "", description: str = "") -> Project:
    archive_bytes = read_upload_limited(upload)
    files, skipped = parse_zip_archive(archive_bytes)
    display_name = sanitize_project_name(
        name, project_name_from_archive(getattr(upload, "name", ""))
    )
    return create_project_with_files(
        owner,
        name=display_name,
        description=description,
        source_type=Project.SourceType.ZIP,
        files=files,
        skipped_files_count=skipped,
    )
