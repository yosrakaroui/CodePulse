from projects.models import Project, ProjectFile
from projects.services.exceptions import ImportRejected
from projects.services.payloads import ImportedFile
from projects.tasks import import_git_project


def make_project(user, *, status=Project.ImportStatus.PENDING, source_type=Project.SourceType.GIT):
    return Project.objects.create(
        owner=user,
        name="Dépôt",
        source_type=source_type,
        source_url="https://example.com/owner/repo.git",
        import_status=status,
    )


def sample_files() -> list[ImportedFile]:
    return [
        ImportedFile(
            path="app.py",
            language="python",
            size=10,
            sha256="a" * 64,
            content="print(1)\n",
        )
    ]


def test_task_stores_files_and_marks_project_completed(db, user, monkeypatch):
    project = make_project(user)
    monkeypatch.setattr(
        "projects.tasks.collect_git_repository",
        lambda url: (sample_files(), 3),
    )

    result = import_git_project.run(str(project.id))

    project.refresh_from_db()
    assert result == "completed"
    assert project.import_status == Project.ImportStatus.COMPLETED
    assert project.import_error == ""
    assert project.files_count == 1
    assert project.skipped_files_count == 3
    stored = ProjectFile.objects.get(project=project)
    assert stored.path == "app.py"
    assert stored.content == "print(1)\n"


def test_task_marks_project_failed_on_safe_import_error(db, user, monkeypatch):
    project = make_project(user)

    def fail(url):
        raise ImportRejected("Le dépôt est inaccessible.")

    monkeypatch.setattr("projects.tasks.collect_git_repository", fail)

    result = import_git_project.run(str(project.id))

    project.refresh_from_db()
    assert result == "failed"
    assert project.import_status == Project.ImportStatus.FAILED
    assert project.import_error == "Le dépôt est inaccessible."
    assert ProjectFile.objects.filter(project=project).count() == 0


def test_task_hides_unexpected_error_details(db, user, monkeypatch):
    project = make_project(user)

    def fail(url):
        raise RuntimeError("boom https://user:secret@internal.example")

    monkeypatch.setattr("projects.tasks.collect_git_repository", fail)

    result = import_git_project.run(str(project.id))

    project.refresh_from_db()
    assert result == "failed"
    assert project.import_status == Project.ImportStatus.FAILED
    assert "boom" not in project.import_error
    assert "secret" not in project.import_error
    assert project.import_error == "L'import du dépôt a échoué pour une raison interne."


def test_task_ignores_completed_project(db, user, monkeypatch):
    project = make_project(user, status=Project.ImportStatus.COMPLETED)
    called = []
    monkeypatch.setattr(
        "projects.tasks.collect_git_repository",
        lambda url: called.append(url) or (sample_files(), 0),
    )

    result = import_git_project.run(str(project.id))

    assert result == "ignored"
    assert called == []
    project.refresh_from_db()
    assert project.import_status == Project.ImportStatus.COMPLETED


def test_task_ignores_missing_project(db):
    assert import_git_project.run("00000000-0000-0000-0000-000000000000") == "ignored"


def test_task_ignores_non_git_project(db, user, monkeypatch):
    project = make_project(user, source_type=Project.SourceType.ZIP)
    called = []
    monkeypatch.setattr(
        "projects.tasks.collect_git_repository",
        lambda url: called.append(url) or (sample_files(), 0),
    )

    assert import_git_project.run(str(project.id)) == "ignored"
    assert called == []


def test_task_can_retry_a_failed_project(db, user, monkeypatch):
    project = make_project(user, status=Project.ImportStatus.FAILED)
    project.import_error = "ancienne erreur"
    project.save(update_fields=["import_error"])
    monkeypatch.setattr(
        "projects.tasks.collect_git_repository",
        lambda url: (sample_files(), 0),
    )

    assert import_git_project.run(str(project.id)) == "completed"

    project.refresh_from_db()
    assert project.import_status == Project.ImportStatus.COMPLETED
    assert project.import_error == ""
    assert project.files_count == 1


def test_task_is_discovered_by_celery():
    from config.celery import app

    app.autodiscover_tasks(force=True)
    assert "projects.import_git" in app.tasks
