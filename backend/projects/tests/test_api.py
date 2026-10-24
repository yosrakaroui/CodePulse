import io
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient

from projects.models import Project, ProjectFile
from projects.tasks import import_git_project
from projects.tests.factories import make_project, make_source


def build_zip(entries) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in entries:
            archive.writestr(name, content)
    return buffer.getvalue()


def zip_upload(name="project.zip", entries=None) -> SimpleUploadedFile:
    entries = entries or [("src/app.py", "print('ok')\n"), ("README.md", "# Doc\n")]
    return SimpleUploadedFile(name, build_zip(entries), content_type="application/zip")


def other_client(other_user) -> APIClient:
    client = APIClient()
    client.force_authenticate(other_user)
    return client


def test_project_endpoints_require_authentication(api_client):
    assert api_client.get("/api/projects/").status_code == 401
    assert api_client.post("/api/projects/", {"name": "X"}, format="json").status_code == 401
    assert api_client.get("/api/projects/import/zip/").status_code == 401


def test_create_list_and_retrieve_manual_project(auth_client, user, other_user):
    response = auth_client.post(
        "/api/projects/",
        {"name": "Mon projet", "description": "Description", "owner": str(other_user.id)},
        format="json",
    )
    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Mon projet"
    assert body["source_type"] == Project.SourceType.MANUAL
    assert body["import_status"] == Project.ImportStatus.COMPLETED
    assert body["source_url"] == ""
    assert body["files_count"] == 0

    project = Project.objects.get(id=body["id"])
    assert project.owner == user

    listing = auth_client.get("/api/projects/")
    assert listing.status_code == 200
    assert listing.json()["count"] == 1
    assert listing.json()["results"][0]["id"] == body["id"]

    detail = auth_client.get(f"/api/projects/{body['id']}/")
    assert detail.status_code == 200
    assert detail.json()["name"] == "Mon projet"


def test_project_accepts_and_updates_sonarqube_key(auth_client, user):
    response = auth_client.post(
        "/api/projects/",
        {"name": "Sonar", "sonarqube_project_key": " my-org_app:service "},
        format="json",
    )
    assert response.status_code == 201
    assert response.json()["sonarqube_project_key"] == "my-org_app:service"
    project = Project.objects.get(id=response.json()["id"])
    assert project.sonarqube_project_key == "my-org_app:service"

    updated = auth_client.patch(
        f"/api/projects/{project.id}/",
        {"sonarqube_project_key": "other.key"},
        format="json",
    )
    assert updated.status_code == 200
    project.refresh_from_db()
    assert project.sonarqube_project_key == "other.key"

    cleared = auth_client.patch(
        f"/api/projects/{project.id}/",
        {"sonarqube_project_key": ""},
        format="json",
    )
    assert cleared.status_code == 200
    project.refresh_from_db()
    assert project.sonarqube_project_key == ""


@pytest.mark.parametrize(
    "key",
    ["has space", "a/b", "a?b", "a#b", "a@b", "é", "x" * 401],
)
def test_project_rejects_invalid_sonarqube_key(auth_client, key):
    response = auth_client.post(
        "/api/projects/",
        {"name": "Sonar", "sonarqube_project_key": key},
        format="json",
    )

    assert response.status_code == 400
    assert Project.objects.count() == 0


def test_project_update_is_limited_to_name_and_description(auth_client, user):
    project = Project.objects.create(owner=user, name="Avant")
    response = auth_client.patch(
        f"/api/projects/{project.id}/",
        {"name": "Après", "description": "Nouveau", "source_type": "git"},
        format="json",
    )
    assert response.status_code == 200
    project.refresh_from_db()
    assert project.name == "Après"
    assert project.description == "Nouveau"
    assert project.source_type == Project.SourceType.MANUAL


@pytest.mark.parametrize("name", ["", "   ", "\t\n"])
def test_project_name_cannot_be_blank(auth_client, name):
    response = auth_client.post("/api/projects/", {"name": name}, format="json")
    assert response.status_code == 400
    assert Project.objects.count() == 0


def test_project_owner_isolation(auth_client, user, other_user):
    project = Project.objects.create(owner=user, name="Privé")
    stranger = other_client(other_user)

    assert stranger.get(f"/api/projects/{project.id}/").status_code == 404
    assert (
        stranger.patch(f"/api/projects/{project.id}/", {"name": "Hack"}, format="json").status_code
        == 404
    )
    assert stranger.delete(f"/api/projects/{project.id}/").status_code == 404
    assert stranger.get(f"/api/projects/{project.id}/files/").status_code == 404
    assert stranger.get("/api/projects/").json()["count"] == 0

    assert auth_client.delete(f"/api/projects/{project.id}/").status_code == 204
    assert Project.objects.filter(id=project.id).count() == 0


def test_project_invalid_uuid_returns_404(auth_client):
    assert auth_client.get("/api/projects/not-a-uuid/").status_code == 404


def test_zip_import_creates_project_and_lists_files(auth_client, user, other_user):
    response = auth_client.post(
        "/api/projects/import/zip/",
        {"file": zip_upload(), "name": "Import ZIP"},
        format="multipart",
    )
    assert response.status_code == 201
    body = response.json()
    assert body["source_type"] == Project.SourceType.ZIP
    assert body["import_status"] == Project.ImportStatus.COMPLETED
    assert body["files_count"] == 2
    assert body["skipped_files_count"] == 0
    assert "content" not in body

    project_id = body["id"]
    files = auth_client.get(f"/api/projects/{project_id}/files/")
    assert files.status_code == 200
    paths = {item["path"] for item in files.json()["results"]}
    assert paths == {"README.md", "src/app.py"}
    assert all("content" not in item for item in files.json()["results"])

    assert (
        auth_client.get(f"/api/projects/{project_id}/files/?language=python").json()["count"] == 1
    )
    assert auth_client.get(f"/api/projects/{project_id}/files/?q=README").json()["count"] == 1
    assert other_client(other_user).get(f"/api/projects/{project_id}/files/").status_code == 404


def test_zip_import_uses_filename_as_default_name(auth_client):
    response = auth_client.post(
        "/api/projects/import/zip/",
        {"file": zip_upload(name="mon-depot.zip")},
        format="multipart",
    )
    assert response.status_code == 201
    assert response.json()["name"] == "mon-depot"


def test_zip_import_rejects_invalid_archive_without_creating_project(auth_client):
    response = auth_client.post(
        "/api/projects/import/zip/",
        {"file": SimpleUploadedFile("bad.zip", b"not a zip", content_type="application/zip")},
        format="multipart",
    )
    assert response.status_code == 400
    assert response.json()["error"]["code"] == "validation_error"
    assert Project.objects.count() == 0


def test_zip_import_rejects_missing_file(auth_client):
    response = auth_client.post(
        "/api/projects/import/zip/",
        {"name": "Sans fichier"},
        format="multipart",
    )
    assert response.status_code == 400
    assert Project.objects.count() == 0


def test_zip_import_delete_cascades_files(auth_client, user):
    response = auth_client.post(
        "/api/projects/import/zip/",
        {"file": zip_upload()},
        format="multipart",
    )
    project_id = response.json()["id"]
    assert ProjectFile.objects.filter(project_id=project_id).count() == 2

    assert auth_client.delete(f"/api/projects/{project_id}/").status_code == 204
    assert ProjectFile.objects.filter(project_id=project_id).count() == 0


@pytest.mark.parametrize(
    "url",
    [
        "http://github.com/owner/repo.git",
        "https://127.0.0.1/owner/repo.git",
        "https://user:pass@github.com/owner/repo.git",
        "https://github.com:22/owner/repo.git",
        "https://github.com/owner/repo.git?ref=main",
    ],
)
def test_git_import_rejects_unsafe_urls(auth_client, url):
    response = auth_client.post("/api/projects/import/git/", {"url": url}, format="json")
    assert response.status_code == 400
    assert Project.objects.count() == 0


def test_git_import_enqueues_task_and_returns_202(auth_client, user, monkeypatch):
    enqueued = []
    monkeypatch.setattr(
        "projects.api.views.import_git_project.delay",
        lambda project_id: enqueued.append(project_id),
    )

    response = auth_client.post(
        "/api/projects/import/git/",
        {"url": "https://github.com/owner/my-repo.git"},
        format="json",
    )

    assert response.status_code == 202
    body = response.json()
    assert body["source_type"] == Project.SourceType.GIT
    assert body["import_status"] == Project.ImportStatus.PENDING
    assert body["name"] == "my-repo"
    assert body["source_url"] == "https://github.com/owner/my-repo.git"
    project = Project.objects.get(id=body["id"])
    assert project.owner == user
    assert enqueued == [str(project.id)]


def test_git_import_returns_503_when_queue_is_unavailable(auth_client, monkeypatch):
    def fail(project_id):
        raise RuntimeError("broker password=supersecret")

    monkeypatch.setattr("projects.api.views.import_git_project.delay", fail)

    response = auth_client.post(
        "/api/projects/import/git/",
        {"url": "https://github.com/owner/repo.git"},
        format="json",
    )

    assert response.status_code == 503
    body = response.json()
    assert body["error"]["code"] == "import_unavailable"
    assert "supersecret" not in response.text
    project = Project.objects.get()
    assert project.import_status == Project.ImportStatus.FAILED
    assert "supersecret" not in project.import_error


def test_git_task_import_is_referenced_by_view():
    assert import_git_project.name == "projects.import_git"


def test_project_file_content_requires_authentication(api_client, user):
    project = make_project(user)
    file = project.files.get()
    response = api_client.get(f"/api/projects/{project.id}/files/{file.id}/")
    assert response.status_code == 401


def test_project_file_content_returns_source_for_owner(auth_client, user):
    source = "print('bonjour')\n"
    project = make_project(user, [make_source("src/app.py", source)])
    file = project.files.get(path="src/app.py")

    response = auth_client.get(f"/api/projects/{project.id}/files/{file.id}/")

    assert response.status_code == 200
    assert response.json()["content"] == source
    assert response.json()["path"] == "src/app.py"
    assert response["Cache-Control"] == "private, no-store"
    assert response["X-Content-Type-Options"] == "nosniff"


def test_project_file_content_is_owner_only(auth_client, user, other_user):
    project = make_project(other_user)
    file = project.files.get()

    response = auth_client.get(f"/api/projects/{project.id}/files/{file.id}/")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


def test_project_file_content_rejects_file_from_another_project(auth_client, user):
    owner_project = make_project(user, name="Projet 1")
    other_project = make_project(user, name="Projet 2")
    file = other_project.files.get()

    response = auth_client.get(f"/api/projects/{owner_project.id}/files/{file.id}/")

    assert response.status_code == 404
