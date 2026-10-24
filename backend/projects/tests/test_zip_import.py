import io
import stat
import warnings
import zipfile

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile

from projects.models import Project, ProjectFile
from projects.services.exceptions import ImportRejected
from projects.services.payloads import ImportedFile
from projects.services.zip_import import import_zip, parse_zip_archive


def build_zip(entries, *, compression=zipfile.ZIP_DEFLATED) -> bytes:
    buffer = io.BytesIO()
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with zipfile.ZipFile(buffer, "w", compression) as archive:
            for name, content in entries:
                data = content.encode("utf-8") if isinstance(content, str) else content
                archive.writestr(name, data)
    return buffer.getvalue()


def mark_encrypted(archive_bytes: bytes) -> bytes:
    mutable = bytearray(archive_bytes)
    position = 0
    while True:
        position = mutable.find(b"PK\x03\x04", position)
        if position < 0:
            break
        mutable[position + 6] |= 0x01
        position += 4
    position = 0
    while True:
        position = mutable.find(b"PK\x01\x02", position)
        if position < 0:
            break
        mutable[position + 8] |= 0x01
        position += 4
    return bytes(mutable)


def test_parse_valid_archive_skips_unsupported_and_sensitive_files():
    archive = build_zip(
        [
            ("src/app.py", "print('ok')\n"),
            ("README.md", "# Documentation\n"),
            ("empty.py", ""),
            ("assets/logo.png", b"\x89PNG\r\n"),
            ("binary.py", b"\x00\x01\x02"),
            ("node_modules/lib/index.js", "module.exports = 1;\n"),
            (".env", "SECRET=1\n"),
            ("notes.txt", "notes\n"),
        ]
    )

    files, skipped = parse_zip_archive(archive)

    assert {item.path for item in files} == {"README.md", "empty.py", "src/app.py"}
    assert skipped == 5
    by_path = {item.path: item for item in files}
    assert by_path["src/app.py"].language == "python"
    assert by_path["src/app.py"].content == "print('ok')\n"
    assert by_path["src/app.py"].size == len(b"print('ok')\n")
    assert len(by_path["src/app.py"].sha256) == 64


def test_parse_archive_detects_utf8_and_binary():
    archive = build_zip(
        [
            ("latin.py", b"caf\xe9 = 1\n"),
            ("binary.py", b"D\x00T"),
        ]
    )
    with pytest.raises(ImportRejected, match="aucun fichier texte"):
        parse_zip_archive(archive)


def test_import_zip_creates_project_and_files(db, user):
    archive = build_zip(
        [
            ("src/app.py", "print('ok')\n"),
            ("docs/readme.md", "# Doc\n"),
        ]
    )
    upload = SimpleUploadedFile("demo.zip", archive, content_type="application/zip")

    project = import_zip(owner=user, upload=upload, name="Import test", description="Desc")

    assert project.owner == user
    assert project.name == "Import test"
    assert project.source_type == Project.SourceType.ZIP
    assert project.import_status == Project.ImportStatus.COMPLETED
    assert project.files_count == 2
    assert project.skipped_files_count == 0
    assert ProjectFile.objects.filter(project=project).count() == 2


def test_import_zip_derives_name_from_filename(db, user):
    archive = build_zip([("app.py", "print(1)\n")])
    upload = SimpleUploadedFile("mon-projet.zip", archive)
    project = import_zip(owner=user, upload=upload)
    assert project.name == "mon-projet"


@pytest.mark.parametrize(
    "path",
    ["../evil.py", "/etc/passwd", "..\\evil.py", "a/../../evil.py", "C:evil.py"],
)
def test_zip_rejects_path_traversal_without_creating_project(db, user, path):
    archive = build_zip([(path, "print(1)\n")])
    upload = SimpleUploadedFile("evil.zip", archive)
    with pytest.raises(ImportRejected):
        import_zip(owner=user, upload=upload)
    assert Project.objects.count() == 0


def test_zip_rejects_symlink_entries(db, user):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        info = zipfile.ZipInfo("link.py")
        info.external_attr = (stat.S_IFLNK | 0o777) << 16
        archive.writestr(info, "target.py")
    with pytest.raises(ImportRejected, match="liens symboliques"):
        import_zip(owner=user, upload=SimpleUploadedFile("links.zip", buffer.getvalue()))


def test_zip_rejects_special_file_entries(db, user):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        info = zipfile.ZipInfo("pipe.py")
        info.external_attr = (stat.S_IFIFO | 0o644) << 16
        archive.writestr(info, "data")
    with pytest.raises(ImportRejected, match="type de fichier spécial"):
        import_zip(owner=user, upload=SimpleUploadedFile("special.zip", buffer.getvalue()))


def test_zip_rejects_encrypted_archive(db, user):
    archive = mark_encrypted(build_zip([("app.py", "print(1)\n")]))
    with pytest.raises(ImportRejected, match="chiffrées"):
        import_zip(owner=user, upload=SimpleUploadedFile("secret.zip", archive))


def test_zip_rejects_duplicate_paths(db, user):
    archive = build_zip([("app.py", "a"), ("app.py", "b")])
    with pytest.raises(ImportRejected, match="dupliqués"):
        import_zip(owner=user, upload=SimpleUploadedFile("dupes.zip", archive))


def test_zip_rejects_duplicate_paths_after_unicode_normalization(db, user):
    archive = build_zip([("cafe\u0301.py", "a"), ("café.py", "b")])
    with pytest.raises(ImportRejected, match="dupliqués"):
        import_zip(owner=user, upload=SimpleUploadedFile("dupes.zip", archive))


def test_zip_rejects_too_many_entries(db, user, settings):
    settings.MAX_ZIP_FILES = 3
    archive = build_zip([(f"file{i}.py", "x") for i in range(4)])
    with pytest.raises(ImportRejected, match="trop d'entrées"):
        import_zip(owner=user, upload=SimpleUploadedFile("many.zip", archive))


def test_zip_rejects_uncompressed_limit(db, user, settings):
    settings.MAX_ZIP_UNCOMPRESSED_BYTES = 100
    archive = build_zip([("app.py", b"x" * 200)], compression=zipfile.ZIP_STORED)
    with pytest.raises(ImportRejected, match="décompressé"):
        import_zip(owner=user, upload=SimpleUploadedFile("big.zip", archive))


def test_zip_rejects_suspicious_compression_ratio(db, user, settings):
    settings.MAX_ZIP_COMPRESSION_RATIO = 10
    archive = build_zip([("padding.py", b"0" * (1024 * 1024))])
    with pytest.raises(ImportRejected, match="taux de compression"):
        import_zip(owner=user, upload=SimpleUploadedFile("bomb.zip", archive))


def test_zip_rejects_oversized_upload(db, user, settings):
    settings.MAX_ZIP_UPLOAD_BYTES = 10
    archive = build_zip([("app.py", "print(1)\n")])
    with pytest.raises(ImportRejected, match="taille maximale"):
        import_zip(owner=user, upload=SimpleUploadedFile("big.zip", archive))


def test_zip_skips_individual_oversized_file(db, user, settings):
    settings.MAX_PROJECT_FILE_BYTES = 10
    archive = build_zip(
        [("small.py", "x = 1\n"), ("big.py", b"x" * 20)],
        compression=zipfile.ZIP_STORED,
    )
    upload = SimpleUploadedFile("mixed.zip", archive)
    files, skipped = parse_zip_archive(upload.read())
    assert [item.path for item in files] == ["small.py"]
    assert skipped == 1


def test_zip_rejects_unsupported_only_archive(db, user):
    archive = build_zip([("image.png", b"\x89PNG")])
    with pytest.raises(ImportRejected, match="aucun fichier texte"):
        import_zip(owner=user, upload=SimpleUploadedFile("image.zip", archive))


def test_zip_rejects_invalid_archive(db, user):
    with pytest.raises(ImportRejected, match="ZIP valide"):
        import_zip(owner=user, upload=SimpleUploadedFile("not.zip", b"not a zip"))


def test_imported_file_payload_is_immutable():
    item = ImportedFile(path="a.py", language="python", size=1, sha256="a" * 64, content="x")
    with pytest.raises(AttributeError):
        item.path = "b.py"
