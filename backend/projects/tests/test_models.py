from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.http import Http404
from django.utils import timezone

from projects.models import Project, ProjectFile
from projects.selectors.projects import files_for_project, get_project_for_user, projects_for_user


def make_project(user, name, **kwargs):
    return Project.objects.create(owner=user, name=name, **kwargs)


def test_project_defaults_and_ordering(db, user):
    older = make_project(user, "Ancien")
    recent = make_project(user, "Récent")
    Project.objects.filter(id=older.id).update(created_at=timezone.now() - timedelta(days=1))

    assert list(projects_for_user(user)) == [recent, older]
    assert recent.source_type == Project.SourceType.MANUAL
    assert recent.import_status == Project.ImportStatus.COMPLETED
    assert str(recent) == "Récent"


def test_project_files_cascade(db, user):
    project = make_project(user, "Projet")
    ProjectFile.objects.create(
        project=project,
        path="a.py",
        language="python",
        size=1,
        sha256="a" * 64,
        content="x",
    )
    project.delete()
    assert ProjectFile.objects.count() == 0


def test_file_path_is_unique_per_project_only(db, user):
    first = make_project(user, "Premier")
    second = make_project(user, "Second")
    ProjectFile.objects.create(
        project=first, path="a.py", language="python", size=1, sha256="a" * 64, content="x"
    )
    ProjectFile.objects.create(
        project=second, path="a.py", language="python", size=1, sha256="b" * 64, content="y"
    )
    with pytest.raises(IntegrityError), transaction.atomic():
        ProjectFile.objects.create(
            project=first,
            path="a.py",
            language="python",
            size=1,
            sha256="c" * 64,
            content="z",
        )


def test_selectors_enforce_ownership(db, user, other_user):
    project = make_project(user, "Projet")
    ProjectFile.objects.create(
        project=project, path="src/b.py", language="python", size=1, sha256="a" * 64, content="x"
    )
    ProjectFile.objects.create(
        project=project, path="docs/a.md", language="markdown", size=1, sha256="b" * 64, content="y"
    )

    assert list(projects_for_user(other_user)) == []
    with pytest.raises(Http404):
        get_project_for_user(other_user, project.id)
    assert get_project_for_user(user, project.id) == project
    assert [item.path for item in files_for_project(project, language="python")] == ["src/b.py"]
    assert [item.path for item in files_for_project(project, search="docs")] == ["docs/a.md"]
