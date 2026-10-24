import os
import subprocess
import sys
from pathlib import Path

from django.conf import settings

BACKEND_DIR = Path(settings.BASE_DIR)


def _import_prod(overrides: dict[str, str]) -> subprocess.CompletedProcess:
    env = os.environ.copy()
    for key in [
        "DJANGO_SECRET_KEY",
        "DJANGO_ALLOWED_HOSTS",
        "DJANGO_CSRF_TRUSTED_ORIGINS",
        "ENABLE_API_DOCS",
    ]:
        env.pop(key, None)
    env.update(overrides)
    env["PYTHONPATH"] = str(BACKEND_DIR)
    env["DJANGO_SETTINGS_MODULE"] = "config.settings.prod"
    return subprocess.run(
        [sys.executable, "-c", "import config.settings.prod"],
        cwd=BACKEND_DIR,
        env=env,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


def test_prod_rejects_default_or_short_secret_key():
    result = _import_prod({})

    assert result.returncode != 0
    assert "DJANGO_SECRET_KEY" in result.stderr


def test_prod_requires_allowed_hosts():
    result = _import_prod(
        {
            "DJANGO_SECRET_KEY": "x" * 64,
            "DJANGO_CSRF_TRUSTED_ORIGINS": "https://app.example.com",
        }
    )

    assert result.returncode != 0
    assert "DJANGO_ALLOWED_HOSTS" in result.stderr


def test_prod_requires_csrf_trusted_origins():
    result = _import_prod(
        {
            "DJANGO_SECRET_KEY": "x" * 64,
            "DJANGO_ALLOWED_HOSTS": "app.example.com",
        }
    )

    assert result.returncode != 0
    assert "DJANGO_CSRF_TRUSTED_ORIGINS" in result.stderr


def test_prod_accepts_explicit_secure_configuration():
    result = _import_prod(
        {
            "DJANGO_SECRET_KEY": "x" * 64,
            "DJANGO_ALLOWED_HOSTS": "app.example.com",
            "DJANGO_CSRF_TRUSTED_ORIGINS": "https://app.example.com",
        }
    )

    assert result.returncode == 0, result.stderr
