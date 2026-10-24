from types import SimpleNamespace

import pytest
from django.conf import settings

from testing.services.exceptions import SandboxUnavailable, UnsupportedFramework
from testing.services.frameworks import spec_for
from testing.services.sandbox import (
    _container_name,
    docker_command,
    run_in_sandbox,
    sandbox_status,
)


def test_docker_command_enforces_isolation():
    command = docker_command(spec_for("pytest"), run_id="run-1")
    joined = " ".join(command)

    assert command[:2][-1] == "run"
    for flag in (
        "--network none",
        "--read-only",
        "--user 1000:1000",
        "--cap-drop ALL",
        "--security-opt no-new-privileges",
        "--pids-limit",
        "--memory",
        "--memory-swap",
        "--cpus",
        "--tmpfs /workspace",
        "--tmpfs /tmp",
    ):
        assert flag in joined
    assert "-v " not in joined
    assert "--mount" not in command
    assert "--env-file" not in command
    assert "/var/run/docker.sock" not in joined
    assert "/sandbox_sources" not in joined
    spec = spec_for("pytest")
    assert command[-len(spec.command) :] == list(spec.command)


def test_docker_command_only_passes_output_limit_environment():
    command = docker_command(spec_for("pytest"), run_id="run-1")
    env_indexes = [index for index, value in enumerate(command) if value == "--env"]
    env_values = [command[index + 1] for index in env_indexes]

    assert env_values == [f"CODEPULSE_OUTPUT_BYTES={settings.SANDBOX_LOG_MAX_CHARS * 4}"]


def test_container_name_is_sanitized():
    assert _container_name("abc; rm -rf /") == "codepulse-test-abcrm-rf"
    assert _container_name("") == "codepulse-test-run"


def test_unknown_framework_is_rejected():
    with pytest.raises(UnsupportedFramework):
        spec_for("pytest; whoami")


def test_malformed_image_setting_is_rejected(monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_PYTHON_IMAGE", "bad image --privileged")

    with pytest.raises(UnsupportedFramework) as error:
        image = spec_for("pytest").image
        assert image

    assert error.value.code == "sandbox_misconfigured"


def test_disabled_sandbox_reports_disabled(monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", False)

    status = sandbox_status("pytest")

    assert not status.available
    assert status.reason == "sandbox_disabled"


def test_missing_docker_reports_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", True)
    monkeypatch.setattr("testing.services.sandbox.shutil.which", lambda name: None)

    status = sandbox_status("pytest")

    assert not status.available
    assert status.reason == "docker_unavailable"


def test_missing_image_reports_unavailable(monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", True)
    monkeypatch.setattr("testing.services.sandbox.shutil.which", lambda name: "docker")
    monkeypatch.setattr(
        "testing.services.sandbox.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=1, stdout=b"", stderr=b""),
    )

    status = sandbox_status("pytest")

    assert not status.available
    assert status.reason == "image_missing"


def test_available_sandbox_reports_ready(monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", True)
    monkeypatch.setattr("testing.services.sandbox.shutil.which", lambda name: "docker")
    monkeypatch.setattr(
        "testing.services.sandbox.subprocess.run",
        lambda *args, **kwargs: SimpleNamespace(returncode=0, stdout=b"sha256:x", stderr=b""),
    )

    status = sandbox_status("jest")

    assert status.available
    assert status.reason == "sandbox_ready"


def test_run_in_sandbox_refuses_when_disabled(monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", False)

    with pytest.raises(SandboxUnavailable):
        run_in_sandbox("pytest", object(), run_id="run-1")
