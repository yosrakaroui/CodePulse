import pytest

from projects.services.exceptions import UnsafePath
from projects.services.paths import is_ignored_path, is_secret_path, normalize_path


@pytest.mark.parametrize(
    "raw",
    [
        "src/app.py",
        "README.md",
        "a/b/c.ts",
        "fichier accentué.py",
        "dir/with space/file.js",
    ],
)
def test_normalize_path_accepts_safe_paths(raw):
    assert normalize_path(raw) == raw


def test_normalize_path_applies_nfc():
    assert normalize_path("cafe\u0301.py") == "café.py"


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "../evil.py",
        "a/../../evil.py",
        "/etc/passwd",
        "C:\\Windows\\system.ini",
        "C:file.py",
        "a\\b.py",
        "a//b.py",
        "a/./b.py",
        "a/",
        "./a.py",
        "a/\x00b.py",
        "a/\tb.py",
        "CON.py",
        "src/aux.txt",
        "src/what?.py",
        "src/name<1>.py",
        "src/file.",
        "src/ leading.py",
        "src/trailing.py ",
        "src/\u202eapp.py",
        "//server/share/file.py",
        "a/" + "b" * 256 + ".py",
    ],
)
def test_normalize_path_rejects_unsafe_paths(raw):
    with pytest.raises(UnsafePath):
        normalize_path(raw)


def test_path_classification():
    assert is_ignored_path(".git/config")
    assert is_ignored_path("frontend/node_modules/react/index.js")
    assert not is_ignored_path("src/app.py")
    assert is_secret_path(".env")
    assert is_secret_path("config/.env.production")
    assert is_secret_path("keys/server.pem")
    assert not is_secret_path("src/environment.py")
