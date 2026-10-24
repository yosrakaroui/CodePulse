from __future__ import annotations

from dataclasses import dataclass

from projects.models import ProjectFile


@dataclass(frozen=True, slots=True)
class ProjectSource:
    path: str
    language: str
    content: str


def load_project_sources(project_id) -> list[ProjectSource]:
    rows = (
        ProjectFile.objects.filter(project_id=project_id)
        .order_by("path")
        .values_list("path", "language", "content")
        .iterator(chunk_size=100)
    )
    return [
        ProjectSource(path=path, language=language, content=content)
        for path, language, content in rows
    ]
