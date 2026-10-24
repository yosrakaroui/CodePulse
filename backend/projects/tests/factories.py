import hashlib

from projects.models import Project
from projects.services.languages import detect_language
from projects.services.payloads import ImportedFile
from projects.services.project_service import create_manual_project, create_project_with_files


def make_source(path: str, content: str, language: str | None = None) -> ImportedFile:
    encoded = content.encode("utf-8")
    return ImportedFile(
        path=path,
        language=language or detect_language(path) or "text",
        size=len(encoded),
        sha256=hashlib.sha256(encoded).hexdigest(),
        content=content,
    )


def make_project(user, files=None, *, name: str = "Projet d'analyse") -> Project:
    files = files if files is not None else [make_source("app.py", "print('ok')\n")]
    return create_project_with_files(
        owner=user,
        name=name,
        description="",
        source_type="manual",
        files=files,
        skipped_files_count=0,
    )


def make_empty_project(user, *, name: str = "Projet vide") -> Project:
    return create_manual_project(user, name=name)


def set_import_status(project, status: str) -> None:
    Project.objects.filter(id=project.id).update(import_status=status)
    project.import_status = status
