from __future__ import annotations

import hashlib
from collections.abc import Iterable

from django.db import transaction

from projects.models import Project, ProjectFile
from projects.services.git_url import repository_name, validate_git_url
from projects.services.naming import sanitize_project_name
from projects.services.payloads import ImportedFile


def project_name_from_archive(filename: str, fallback: str = "Projet importé") -> str:
    name = (filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    if name.lower().endswith(".zip"):
        name = name[:-4]
    return sanitize_project_name(name, fallback)


def create_manual_project(owner, *, name: str, description: str = "") -> Project:
    return Project.objects.create(
        owner=owner,
        name=sanitize_project_name(name, "Projet sans nom"),
        description=description,
        source_type=Project.SourceType.MANUAL,
        import_status=Project.ImportStatus.COMPLETED,
    )


def create_pending_git_project(
    owner,
    *,
    url: str,
    name: str = "",
    description: str = "",
) -> Project:
    safe_url = validate_git_url(url)
    return Project.objects.create(
        owner=owner,
        name=sanitize_project_name(name, repository_name(safe_url)),
        description=description,
        source_type=Project.SourceType.GIT,
        source_url=safe_url,
        import_status=Project.ImportStatus.PENDING,
    )


def imported_files_to_rows(project: Project, files: Iterable[ImportedFile]) -> list[ProjectFile]:
    return [
        ProjectFile(
            project=project,
            path=item.path,
            language=item.language,
            size=item.size,
            sha256=item.sha256,
            content=item.content,
        )
        for item in files
    ]


def replace_project_files(project: Project, files: list[ImportedFile]) -> None:
    with transaction.atomic():
        ProjectFile.objects.filter(project=project).delete()
        ProjectFile.objects.bulk_create(
            imported_files_to_rows(project, files),
            batch_size=200,
        )


def create_project_with_files(
    owner,
    *,
    name: str,
    description: str,
    source_type: str,
    source_url: str = "",
    source_ref: str = "",
    source_repository: str = "",
    files: list[ImportedFile],
    skipped_files_count: int,
) -> Project:
    with transaction.atomic():
        project = Project.objects.create(
            owner=owner,
            name=sanitize_project_name(name, "Projet importé"),
            description=description,
            source_type=source_type,
            source_url=source_url,
            source_ref=source_ref,
            source_repository=source_repository,
            import_status=Project.ImportStatus.COMPLETED,
            files_count=len(files),
            skipped_files_count=skipped_files_count,
        )
        ProjectFile.objects.bulk_create(
            imported_files_to_rows(project, files),
            batch_size=200,
        )
    return project


def file_digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()
