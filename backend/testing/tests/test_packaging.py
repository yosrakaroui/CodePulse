import io
import tarfile

import pytest
from django.conf import settings

from projects.tests.factories import make_empty_project, make_project, make_source
from testing.services.exceptions import SourcePackagingError
from testing.services.packaging import _normalized_path, build_source_archive

pytestmark = pytest.mark.django_db


def test_archive_contains_only_safe_sources(user):
    project = make_project(
        user,
        [
            make_source("src/app.py", "print('ok')\n"),
            make_source("tests/test_app.py", "def test_ok():\n    assert True\n"),
            make_source(".env", "SECRET=do-not-copy\n"),
            make_source(".env.example", "SECRET=\n"),
            make_source("node_modules/pkg/index.js", "module.exports = 1;\n"),
        ],
    )

    archive = build_source_archive(project)

    with tarfile.open(fileobj=io.BytesIO(archive.data), mode="r:") as tar:
        names = sorted(tar.getnames())
    assert names == [".env.example", "src/app.py", "tests/test_app.py"]
    assert archive.files == 3
    assert archive.sensitive_excluded == 1
    assert archive.vcs_excluded == 1
    assert archive.warnings


def test_archive_rejects_too_many_files(user, monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_MAX_SOURCE_FILES", 1)
    project = make_project(
        user,
        [make_source("a.py", "a = 1\n"), make_source("b.py", "b = 2\n")],
    )

    with pytest.raises(SourcePackagingError) as error:
        build_source_archive(project)

    assert error.value.code == "project_too_large"


def test_archive_rejects_too_many_bytes(user, monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_MAX_SOURCE_BYTES", 1024)
    project = make_project(user, [make_source("big.py", "x = 1\n" * 500)])

    with pytest.raises(SourcePackagingError) as error:
        build_source_archive(project)

    assert error.value.code == "project_too_large"


def test_source_iterator_is_closed_when_packaging_fails(monkeypatch):
    closed = []

    class Rows:
        def __init__(self):
            self.done = False

        def __iter__(self):
            return self

        def __next__(self):
            if self.done:
                raise StopIteration
            self.done = True
            return "big.py", "x = 1\n" * 500

        def close(self):
            closed.append(True)

    class FakeQuery:
        def order_by(self, *args):
            return self

        def values_list(self, *args):
            return self

        def iterator(self, *, chunk_size):
            return Rows()

    monkeypatch.setattr(settings, "SANDBOX_MAX_SOURCE_BYTES", 1024)
    monkeypatch.setattr(
        "testing.services.packaging.files_for_project",
        lambda project: FakeQuery(),
    )

    with pytest.raises(SourcePackagingError) as error:
        build_source_archive(object())

    assert error.value.code == "project_too_large"
    assert closed == [True]


def test_empty_project_is_rejected(user):
    project = make_empty_project(user)

    with pytest.raises(SourcePackagingError) as error:
        build_source_archive(project)

    assert error.value.code == "project_empty"


@pytest.mark.parametrize("raw", ["../evil.py", "/etc/passwd", "", "a/\x00b.py", ".."])
def test_unsafe_paths_are_rejected(raw):
    assert _normalized_path(raw) is None


def test_relative_paths_are_normalized():
    assert str(_normalized_path("src\\app.py")) == "src/app.py"
    assert str(_normalized_path("src/./app.py")) == "src/app.py"
