from __future__ import annotations

import json

import pytest
from django.apps import apps
from django.conf import settings

from analysis.services import sonar_scanner
from analysis.services.execution import execute_analysis_run
from analysis.services.sonar_scanner import (
    SCANNER_MEMORY_MB,
    SCANNER_TMP_BYTES,
    SONAR_CONFIG_PATH,
    run_sonar_scanner,
    sonar_scanner_settings,
)
from analysis.tests.factories import make_run
from analysis.tests.test_sonarqube import (
    TOKEN,
    SonarStub,
    configure_sonar,
    issue,
    json_reply,
    set_project_key,
)
from projects.tests.factories import make_project, make_source
from testing.services.packaging import build_archive_from_sources
from testing.services.sandbox import SandboxResult, SandboxStatus, docker_run_command

SOURCES = [
    make_source("app.py", "print('ok')\n"),
    make_source("sonar-project.properties", "sonar.projectKey=pwned\n"),
]


@pytest.fixture
def sonar_stub():
    stub = SonarStub()
    try:
        yield stub
    finally:
        stub.close()


def stub_image_status(
    monkeypatch,
    *,
    available: bool = True,
    reason: str = "sandbox_ready",
) -> None:
    def status(image: str, name: str) -> SandboxStatus:
        return SandboxStatus(name, available, reason, image)

    monkeypatch.setattr(sonar_scanner, "sandbox_image_status", status)


def configure_scanner(
    monkeypatch,
    *,
    scanner: bool = True,
    sonarqube: bool = True,
    token: str = TOKEN,
    url: str = "https://sonar.example.com",
    timeout: int = 30,
) -> None:
    values = {
        "SONARQUBE_SCANNER_ENABLED": scanner,
        "SONARQUBE_ENABLED": sonarqube,
        "SONARQUBE_TOKEN": token,
        "SONARQUBE_URL": url,
        "SONARQUBE_TIMEOUT_SECONDS": 5,
        "SONARQUBE_MAX_ISSUES": 200,
        "SONARQUBE_VERIFY_TLS": True,
        "SONARQUBE_ALLOW_INSECURE_HTTP": False,
        "SONARQUBE_SCANNER_TIMEOUT_SECONDS": timeout,
        "SANDBOX_ENABLED": True,
        "SANDBOX_SONAR_NETWORK": "codepulseai_sonar",
    }
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)


def sandbox_result(
    output: str = "",
    *,
    exit_code: int | None = 0,
    timed_out: bool = False,
    cleaned: bool = True,
    docker_error: bool = False,
) -> SandboxResult:
    return SandboxResult(
        exit_code=exit_code,
        timed_out=timed_out,
        output=output,
        stderr="",
        duration_ms=90,
        cleaned=cleaned,
        container_name="codepulse-analysis-sonarqube-fake",
        docker_error=docker_error,
    )


class SandboxSpy:
    def __init__(self, result: SandboxResult | None = None) -> None:
        self.calls: list[dict] = []
        self.result = result or sandbox_result()

    def __call__(self, **kwargs) -> SandboxResult:
        self.calls.append(kwargs)
        return self.result


def run_scanner(*, project_key: str = "codepulse-project"):
    archive = build_archive_from_sources(SOURCES, exclude_analyzer_configs=True)
    return run_sonar_scanner(archive=archive, run_id="run-1", project_key=project_key)


def test_scanner_is_disabled_by_default(monkeypatch):
    monkeypatch.setattr(settings, "SONARQUBE_SCANNER_ENABLED", False)
    monkeypatch.setattr(settings, "SONARQUBE_ENABLED", True)
    monkeypatch.setattr(settings, "SONARQUBE_URL", "https://sonar.example.com")
    monkeypatch.setattr(settings, "SONARQUBE_TOKEN", TOKEN)
    spy = SandboxSpy()
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    status = sonar_scanner_settings()
    result = run_scanner()

    assert status.enabled is False
    assert status.reason == "scanner_disabled"
    assert result.status == "skipped"
    assert result.reason == "scanner_disabled"
    assert spy.calls == []


def test_scanner_requires_the_sonarqube_integration(monkeypatch):
    configure_scanner(monkeypatch, sonarqube=False)
    spy = SandboxSpy()
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    status = sonar_scanner_settings()
    result = run_scanner()

    assert status.enabled is False
    assert status.reason == "sonarqube_disabled"
    assert result.status == "skipped"
    assert spy.calls == []


def test_scanner_requires_a_token(monkeypatch):
    configure_scanner(monkeypatch, token="")
    stub_image_status(monkeypatch)
    spy = SandboxSpy()
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    status = sonar_scanner_settings()
    result = run_scanner()

    assert status.enabled is True
    assert status.available is False
    assert status.reason == "token_missing"
    assert result.status == "unavailable"
    assert result.warnings[0]["code"] == "scanner_unavailable"
    assert spy.calls == []


def test_scanner_requires_a_built_image(monkeypatch):
    configure_scanner(monkeypatch)
    stub_image_status(monkeypatch, available=False, reason="image_missing")
    spy = SandboxSpy()
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    result = run_scanner()

    assert result.status == "unavailable"
    assert result.reason == "image_missing"
    assert spy.calls == []


def test_scanner_uses_the_application_config_and_never_leaks_the_token(monkeypatch):
    configure_scanner(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(sandbox_result())
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    result = run_scanner(project_key="codepulse-project")

    assert result.status == "completed"
    assert result.exit_code == 0
    call = spy.calls[0]
    command = list(call["command"])
    assert command[:2] == ["sonar-scanner", f"-Dproject.settings={SONAR_CONFIG_PATH}"]
    assert "-Dsonar.projectKey=codepulse-project" in command
    assert "-Dsonar.host.url=https://sonar.example.com" in command
    assert "-Dsonar.qualitygate.wait=true" in command
    assert SONAR_CONFIG_PATH == "/opt/codepulse/sonar/sonar-project.properties"
    assert not any("sonar-project.properties" in part and "/opt/" not in part for part in command)
    assert call["network"] == "codepulseai_sonar"
    assert call["env"]["SONAR_TOKEN"] == TOKEN
    assert "SONAR_TOKEN" in call["env_passthrough"]
    assert TOKEN not in " ".join(command)
    assert TOKEN not in str(result.warnings)
    assert TOKEN not in repr(result)


def test_docker_arguments_do_not_expose_the_token(monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", True)
    arguments = docker_run_command(
        image="codepulseai/sonar-scanner:local",
        command=("sonar-scanner",),
        run_id="run-1",
        network="codepulseai_sonar",
        env_passthrough=("SONAR_TOKEN",),
    )

    rendered = " ".join(arguments)
    assert "--env SONAR_TOKEN" in rendered
    assert f"--env SONAR_TOKEN={TOKEN}" not in rendered
    assert TOKEN not in rendered


def test_scanner_command_does_not_expose_the_token(monkeypatch):
    configure_scanner(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(sandbox_result())
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    run_scanner()

    assert TOKEN not in " ".join(spy.calls[0]["command"])
    assert TOKEN not in json.dumps(spy.calls[0]["env_passthrough"])


def test_scanner_uses_bounded_sandbox_resources(monkeypatch):
    configure_scanner(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(sandbox_result())
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    run_scanner()

    assert spy.calls[0]["memory_mb"] == SCANNER_MEMORY_MB
    assert spy.calls[0]["tmp_bytes"] == SCANNER_TMP_BYTES
    assert SCANNER_MEMORY_MB >= 1024
    assert SCANNER_MEMORY_MB <= 2048
    assert SCANNER_TMP_BYTES <= 1024 * 1024 * 1024


def test_docker_resources_are_clamped(monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", True)
    arguments = docker_run_command(
        image="codepulseai/sonar-scanner:local",
        command=("sonar-scanner",),
        run_id="run-1",
        memory_mb=999999,
        tmp_bytes=1,
    )

    rendered = " ".join(arguments)
    assert "--memory 4096m" in rendered
    assert "--memory-swap 4096m" in rendered
    assert f"size={SCANNER_TMP_BYTES}" not in rendered
    assert "size=134217728" in rendered


@pytest.mark.parametrize("key", ["", " ", "bad key", "-leading", "a" * 300])
def test_invalid_project_keys_are_not_sent_to_the_scanner(key, monkeypatch):
    configure_scanner(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy()
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    result = run_scanner(project_key=key)

    assert result.status == "skipped"
    assert result.reason in {"project_key_missing", "project_key_invalid"}
    assert spy.calls == []
    assert TOKEN not in str(result.warnings)
    assert TOKEN not in repr(result)


def test_scanner_timeout_is_reported(monkeypatch):
    configure_scanner(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(sandbox_result(timed_out=True, exit_code=None))
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    result = run_scanner()

    assert result.status == "failed"
    assert result.reason == "scanner_timeout"
    assert result.timed_out is True
    assert result.warnings[0]["code"] == "scanner_timeout"
    assert TOKEN not in str(result.warnings)


def test_scanner_docker_failure_is_reported(monkeypatch):
    configure_scanner(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(sandbox_result(exit_code=125, docker_error=True))
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    result = run_scanner()

    assert result.status == "failed"
    assert result.reason == "sandbox_unavailable"
    assert result.warnings[0]["code"] == "scanner_failed"


def test_scanner_nonzero_exit_is_reported(monkeypatch):
    configure_scanner(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(sandbox_result(exit_code=2))
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    result = run_scanner()

    assert result.status == "failed"
    assert result.reason == "scanner_failed"
    assert result.exit_code == 2


def test_quality_gate_failure_keeps_the_scanner_completed(monkeypatch):
    configure_scanner(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(sandbox_result(exit_code=1))
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    result = run_scanner()

    assert result.status == "completed"
    assert result.exit_code == 1
    assert result.warnings[0]["code"] == "quality_gate_failed"


def test_cleanup_failure_adds_a_warning(monkeypatch):
    configure_scanner(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(sandbox_result(cleaned=False))
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)

    result = run_scanner()

    assert result.status == "completed"
    assert result.warnings[0]["code"] == "cleanup_failed"


def test_scanner_uses_the_project_key_and_imports_issues(user, sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    configure_scanner(
        monkeypatch,
        url=sonar_stub.url,
        scanner=True,
    )
    monkeypatch.setattr(settings, "SONARQUBE_ALLOW_INSECURE_HTTP", True)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(sandbox_result())
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)
    project = make_project(user, [make_source("app.py", "eval('1 + 1')\n")])
    set_project_key(project, "codepulse-project")
    sonar_stub.responder = lambda parsed, headers: json_reply(
        {
            "total": 1,
            "issues": [
                issue(
                    key="s1",
                    rule="python:S3649",
                    component="codepulse-project:app.py",
                    line=1,
                    severity="CRITICAL",
                    issue_type="VULNERABILITY",
                )
            ],
        }
    )
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert len(spy.calls) == 1
    command = list(spy.calls[0]["command"])
    assert "-Dsonar.projectKey=codepulse-project" in command
    assert spy.calls[0]["network"] == "codepulseai_sonar"
    assert spy.calls[0]["env"]["SONAR_TOKEN"] == TOKEN
    status = run.analyzer_status["sonarqube"]
    assert status["status"] == "completed"
    assert status["findings"] == 1
    assert status["scanner"] == {
        "status": "completed",
        "reason": "",
        "duration_ms": 90,
        "exit_code": 0,
        "timed_out": False,
        "sandboxed": True,
        "source_egress": True,
    }
    Finding = apps.get_model("findings", "Finding")
    assert Finding.objects.filter(analysis_run_id=run.id, analyzer="sonarqube").count() == 1
    assert TOKEN not in str(run.analyzer_status)
    assert TOKEN not in str(run.warnings)


@pytest.mark.django_db
def test_scanner_unavailable_does_not_block_the_import(user, sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    configure_scanner(monkeypatch, url=sonar_stub.url)
    monkeypatch.setattr(settings, "SONARQUBE_ALLOW_INSECURE_HTTP", True)
    stub_image_status(monkeypatch, available=False, reason="image_missing")
    spy = SandboxSpy()
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)
    project = make_project(user, [make_source("app.py", "eval('1 + 1')\n")])
    set_project_key(project, "codepulse-project")
    sonar_stub.responder = lambda parsed, headers: json_reply(
        {
            "total": 1,
            "issues": [
                issue(
                    key="s1",
                    component="codepulse-project:app.py",
                    line=1,
                )
            ],
        }
    )
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert spy.calls == []
    assert run.analyzer_status["sonarqube"]["status"] == "completed"
    scanner = run.analyzer_status["sonarqube"]["scanner"]
    assert scanner["status"] == "unavailable"
    assert scanner["reason"] == "image_missing"
    assert any(warning["code"] == "scanner_unavailable" for warning in run.warnings)


@pytest.mark.django_db
def test_scanner_failure_does_not_block_the_import(user, sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    configure_scanner(monkeypatch, url=sonar_stub.url)
    monkeypatch.setattr(settings, "SONARQUBE_ALLOW_INSECURE_HTTP", True)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(sandbox_result(exit_code=2))
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)
    project = make_project(user, [make_source("app.py", "eval('1 + 1')\n")])
    set_project_key(project, "codepulse-project")
    sonar_stub.responder = lambda parsed, headers: json_reply({"total": 0, "issues": []})
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert run.analyzer_status["sonarqube"]["status"] == "completed"
    assert run.analyzer_status["sonarqube"]["scanner"]["status"] == "failed"
    assert any(warning["code"] == "scanner_failed" for warning in run.warnings)


@pytest.mark.django_db
def test_scanner_not_configured_adds_no_scanner_status(user, sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    monkeypatch.setattr(settings, "SONARQUBE_SCANNER_ENABLED", False)
    project = make_project(user, [make_source("app.py", "print('ok')\n")])
    set_project_key(project, "codepulse-project")
    sonar_stub.responder = lambda parsed, headers: json_reply({"total": 0, "issues": []})
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert "scanner" not in run.analyzer_status["sonarqube"]


def test_scanner_does_not_use_the_project_sonar_properties(monkeypatch):
    configure_scanner(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(sandbox_result())
    monkeypatch.setattr(sonar_scanner, "run_sandbox_command", spy)
    archive = build_archive_from_sources(SOURCES, exclude_analyzer_configs=True)

    run_sonar_scanner(archive=archive, run_id="run-1", project_key="codepulse-project")

    command = " ".join(spy.calls[0]["command"])
    assert "project.settings=/opt/codepulse/sonar/sonar-project.properties" in command
    assert "pwned" not in command
    assert "sonar.projectKey=pwned" not in json.dumps(spy.calls[0]["env"])
