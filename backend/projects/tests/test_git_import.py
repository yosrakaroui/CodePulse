import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from projects.services.exceptions import GitImportError, ImportRejected
from projects.services.git_import import (
    _collect_from_repository,
    _git_environment,
    clone_command,
    collect_git_repository,
)
from projects.services.git_url import ensure_public_git_host

GIT = shutil.which("git")
if GIT is None:
    pytest.skip("Git est requis pour ces tests.", allow_module_level=True)


def run_git(cwd: Path, *args: str) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    env.update(
        {
            "GIT_AUTHOR_NAME": "Test",
            "GIT_AUTHOR_EMAIL": "test@example.com",
            "GIT_COMMITTER_NAME": "Test",
            "GIT_COMMITTER_EMAIL": "test@example.com",
        }
    )
    return subprocess.run(
        [GIT, *args],
        cwd=cwd,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


def create_bare_repo(tmp_path: Path, files: dict[str, bytes], name: str = "source") -> Path:
    source = tmp_path / name
    source.mkdir()
    run_git(source, "init", "-q")
    for relative, content in files.items():
        target = source / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    run_git(source, "add", "-A")
    run_git(source, "commit", "-q", "-m", "initial")
    bare = tmp_path / f"{name}.git"
    run_git(tmp_path, "clone", "-q", "--bare", str(source), str(bare))
    return bare


def create_repository_with_edge_cases(tmp_path: Path) -> Path:
    source = tmp_path / "edge"
    source.mkdir()
    run_git(source, "init", "-q")
    (source / "src").mkdir()
    (source / "src" / "app.py").write_text("print('ok')\n", encoding="utf-8")
    (source / "README.md").write_text("# Doc\n", encoding="utf-8")
    (source / "binary.py").write_bytes(b"\x00\x01\x02")
    (source / "logo.png").write_bytes(b"\x89PNG\r\n")
    (source / ".env").write_text("SECRET=1\n", encoding="utf-8")
    (source / "node_modules" / "pkg").mkdir(parents=True)
    (source / "node_modules" / "pkg" / "index.js").write_text("x\n", encoding="utf-8")
    try:
        (source / "link.py").symlink_to("src/app.py")
    except OSError as exc:
        pytest.skip(f"liens symboliques indisponibles: {exc}")
    run_git(source, "add", "-A")
    run_git(source, "commit", "-q", "-m", "initial")
    bare = tmp_path / "edge.git"
    run_git(tmp_path, "clone", "-q", "--bare", str(source), str(bare))
    return bare


def test_collects_text_files_without_checkout(tmp_path):
    bare = create_repository_with_edge_cases(tmp_path)
    home = tmp_path / "home"
    home.mkdir()

    files, skipped = _collect_from_repository(bare, home)

    assert {item.path for item in files} == {"README.md", "src/app.py"}
    assert skipped == 5
    assert all("\x00" not in item.content for item in files)


def test_collect_rejects_repository_without_supported_files(tmp_path):
    bare = create_bare_repo(tmp_path, {"logo.png": b"\x89PNG\r\n"})
    home = tmp_path / "home"
    home.mkdir()
    with pytest.raises(ImportRejected, match="aucun fichier texte"):
        _collect_from_repository(bare, home)


def test_collect_rejects_repository_over_size_limit(tmp_path, settings):
    bare = create_bare_repo(tmp_path, {"src/app.py": b"print(1)\n"})
    home = tmp_path / "home"
    home.mkdir()
    settings.GIT_CLONE_MAX_BYTES = 10
    with pytest.raises(GitImportError, match="taille maximale"):
        _collect_from_repository(bare, home)


def test_collect_rejects_too_many_entries(tmp_path, settings):
    bare = create_repository_with_edge_cases(tmp_path)
    home = tmp_path / "home"
    home.mkdir()
    settings.GIT_MAX_FILES = 3
    with pytest.raises(GitImportError, match="trop de fichiers"):
        _collect_from_repository(bare, home)


def test_collect_rejects_selected_files_over_total_limit(tmp_path, settings):
    bare = create_bare_repo(
        tmp_path,
        {
            "a.py": b"1234",
            "b.py": b"5678",
        },
    )
    home = tmp_path / "home"
    home.mkdir()
    settings.MAX_ZIP_UNCOMPRESSED_BYTES = 5
    with pytest.raises(GitImportError, match="taille maximale"):
        _collect_from_repository(bare, home)


def test_clone_command_is_bare_and_hardened(tmp_path):
    command = clone_command("https://github.com/owner/repo.git", tmp_path / "repo.git")
    joined = " ".join(command)

    assert "--bare" in command
    assert "--depth" in command
    assert "--single-branch" in command
    assert "--no-tags" in command
    assert "checkout" not in joined
    assert "protocol.allow=never" in command
    assert "protocol.https.allow=always" in command
    assert "http.followRedirects=false" in command
    assert f"core.hooksPath={os.devnull}" in command
    assert command[-2:] == ["https://github.com/owner/repo.git", str(tmp_path / "repo.git")]


def test_git_environment_excludes_application_secrets(tmp_path):
    home = tmp_path / "home"
    home.mkdir()
    env = _git_environment(home)

    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert env["GIT_ALLOW_PROTOCOL"] == "https"
    assert env["GIT_CONFIG_GLOBAL"] == os.devnull
    assert env["HOME"] == str(home)
    assert "DJANGO_SECRET_KEY" not in env
    assert "ASSISTANT_API_KEY" not in env
    assert "POSTGRES_PASSWORD" not in env
    assert "HTTP_PROXY" not in env
    assert "HTTPS_PROXY" not in env


def test_clone_timeout_kills_the_process(tmp_path, settings):
    from projects.services.git_import import _run_quiet

    home = tmp_path / "home"
    home.mkdir()
    settings.GIT_CLONE_TIMEOUT_SECONDS = 0.2

    with pytest.raises(GitImportError, match="délai"):
        _run_quiet(
            [sys.executable, "-c", "import time; time.sleep(5)"],
            cwd=home,
            env=_git_environment(home),
            timeout=settings.GIT_CLONE_TIMEOUT_SECONDS,
            file_limit=settings.GIT_CLONE_MAX_BYTES,
            timeout_message="Le clonage du dépôt a dépassé le délai autorisé.",
        )


def test_dns_validation_runs_before_clone(tmp_path, monkeypatch):
    called = []
    monkeypatch.setattr(
        "projects.services.git_import.ensure_public_git_host",
        lambda url: (_ for _ in ()).throw(ImportRejected("refusé")),
    )
    monkeypatch.setattr(
        "projects.services.git_import._clone_repository",
        lambda *args: called.append(args),
    )

    with pytest.raises(ImportRejected, match="refusé"):
        collect_git_repository("https://example.com/repo.git")
    assert called == []


def test_temporary_directory_is_cleaned_after_failure(monkeypatch):
    real_tempdir = tempfile.TemporaryDirectory
    created: list[str] = []

    class TrackingTemporaryDirectory:
        def __init__(self, *args, **kwargs):
            self._inner = real_tempdir(*args, **kwargs)
            created.append(self._inner.name)

        def __enter__(self):
            return self._inner.__enter__()

        def __exit__(self, *args):
            return self._inner.__exit__(*args)

    monkeypatch.setattr(
        "projects.services.git_import.tempfile.TemporaryDirectory",
        TrackingTemporaryDirectory,
    )
    monkeypatch.setattr(
        "projects.services.git_import.ensure_public_git_host",
        lambda url: {"1.1.1.1"},
    )

    def fail_clone(url, destination, home):
        (Path(home).parent / "leftover").write_text("x", encoding="utf-8")
        raise GitImportError("échec du clonage")

    monkeypatch.setattr("projects.services.git_import._clone_repository", fail_clone)

    with pytest.raises(GitImportError, match="échec du clonage"):
        collect_git_repository("https://example.com/repo.git")

    assert created
    assert not Path(created[0]).exists()


def test_public_dns_lookup_accepts_example_domain(monkeypatch):
    monkeypatch.setattr(
        "projects.services.git_url.socket.getaddrinfo",
        lambda *args, **kwargs: [
            (2, 1, 6, "", ("93.184.216.34", 443)),
        ],
    )
    assert ensure_public_git_host("https://example.com/repo.git") == {"93.184.216.34"}
