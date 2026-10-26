from __future__ import annotations

import io
import json
import tarfile

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from analysis.services import sandbox_analyzers
from analysis.services.execution import execute_analysis_run
from analysis.services.runner import AnalysisResult
from analysis.services.sandbox_analyzers import (
    ESLINT_CONFIG_PATH,
    ESLINT_SPEC,
    SEMGREP_CONFIG_PATH,
    SEMGREP_SPEC,
    TRUNCATION_MARKER,
    SandboxAnalyzerResult,
    merge_external_result,
    run_external_analyzer,
    run_sandbox_analyzers,
)
from analysis.tests.factories import make_run
from projects.services.sources import ProjectSource
from projects.tests.factories import make_project, make_source
from testing.services.packaging import build_archive_from_sources
from testing.services.sandbox import SandboxResult, SandboxStatus

PYTHON_SOURCE = ProjectSource(
    path="src/app.py",
    language="python",
    content="def run(value):\n    eval(value)\n",
)
JAVASCRIPT_SOURCE = ProjectSource(
    path="web/app.js",
    language="javascript",
    content="function run(value) {\n  eval(value);\n}\n",
)
CONFIG_SOURCES = [
    ProjectSource(
        path=".semgrep.yml",
        language="yaml",
        content="rules:\n  - id: pwned-project-rule\n    message: PWNED_PROJECT_RULE\n",
    ),
    ProjectSource(
        path="eslint.config.js",
        language="javascript",
        content='process.stdout.write("PWNED_ESLINT_CONFIG");\nthrow new Error("pwned");\n',
    ),
    ProjectSource(
        path=".eslintrc",
        language="json",
        content='{"rules": {"no-eval": "off"}}\n',
    ),
    ProjectSource(
        path="package.json",
        language="json",
        content='{"eslintConfig": {"rules": {"no-eval": "off"}}}\n',
    ),
    ProjectSource(
        path="sonar-project.properties",
        language="properties",
        content="sonar.projectKey=pwned\n",
    ),
]


def configure_external(
    monkeypatch,
    *,
    semgrep: bool = True,
    eslint: bool = True,
    sandbox: bool = True,
    semgrep_timeout: int = 60,
    eslint_timeout: int = 60,
) -> None:
    values = {
        "SANDBOX_ENABLED": sandbox,
        "SEMGREP_ENABLED": semgrep,
        "ESLINT_ENABLED": eslint,
        "SEMGREP_TIMEOUT_SECONDS": semgrep_timeout,
        "ESLINT_TIMEOUT_SECONDS": eslint_timeout,
    }
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)


def stub_image_status(
    monkeypatch,
    *,
    available: bool = True,
    reason: str = "sandbox_ready",
) -> None:
    def status(image: str, name: str) -> SandboxStatus:
        return SandboxStatus(name, available, reason, image)

    monkeypatch.setattr(sandbox_analyzers, "sandbox_image_status", status)


def sandbox_result(
    output: str,
    *,
    exit_code: int | None = 0,
    timed_out: bool = False,
    docker_error: bool = False,
    cleaned: bool = True,
) -> SandboxResult:
    return SandboxResult(
        exit_code=exit_code,
        timed_out=timed_out,
        output=output,
        stderr="",
        duration_ms=120,
        cleaned=cleaned,
        container_name="codepulse-analysis-fake",
        docker_error=docker_error,
    )


class SandboxSpy:
    def __init__(self, responses: dict[str, SandboxResult] | None = None) -> None:
        self.calls: list[dict] = []
        self.responses = responses or {}

    def __call__(self, **kwargs) -> SandboxResult:
        self.calls.append(kwargs)
        program = kwargs["command"][0]
        if program not in self.responses:
            raise AssertionError(f"Commande sandbox inattendue : {program}")
        return self.responses[program]


def semgrep_json(results: list[dict], *, errors: list[dict] | None = None) -> str:
    return json.dumps({"results": results, "errors": errors or []})


def semgrep_result(
    *,
    path: str = "src/app.py",
    line: int = 2,
    rule: str = "codepulse.python.eval-exec",
    message: str = "Appel à eval.",
    severity: str = "ERROR",
    category: str = "security",
    confidence: str = "high",
    remediation: str = "Remplacer eval.",
) -> dict:
    return {
        "check_id": rule,
        "path": path,
        "start": {"line": line, "col": 5},
        "end": {"line": line, "col": 16},
        "extra": {
            "message": message,
            "severity": severity,
            "metadata": {
                "category": category,
                "confidence": confidence,
                "remediation": remediation,
            },
        },
    }


def eslint_json(entries: list[dict]) -> str:
    return json.dumps(entries)


def eslint_entry(
    *,
    path: str = "/workspace/web/app.js",
    line: int = 2,
    rule: str = "no-eval",
    message: str = "eval can be harmful.",
) -> dict:
    return {
        "filePath": path,
        "messages": [
            {
                "ruleId": rule,
                "severity": 2,
                "message": message,
                "line": line,
                "column": 3,
                "endLine": line,
                "endColumn": 16,
            }
        ],
    }


def run_spec(spec, output: str, *, sources=None, remaining: int = 10):
    sources = sources if sources is not None else [PYTHON_SOURCE, JAVASCRIPT_SOURCE]
    archive = build_archive_from_sources(sources, exclude_analyzer_configs=True)
    return run_external_analyzer(
        spec,
        archive=archive,
        sources=sources,
        run_id="run-1",
        remaining=remaining,
    )


def test_disabled_analyzers_are_not_executed(monkeypatch):
    configure_external(monkeypatch, semgrep=False, eslint=False)
    stub_image_status(monkeypatch)
    spy = SandboxSpy()
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)
    result = AnalysisResult()

    run_sandbox_analyzers(result, sources=[PYTHON_SOURCE], run_id="run-1")

    assert spy.calls == []
    assert result.analyzer_status == {}


def test_semgrep_runs_with_application_config_without_network(monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy({"semgrep": sandbox_result(semgrep_json([semgrep_result()]))})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)

    result = run_spec(SEMGREP_SPEC, spy.responses["semgrep"].output)

    assert result.status == "completed"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.analyzer == "semgrep"
    assert finding.rule_id == "SEMGREP-codepulse.python.eval-exec"
    assert finding.category == "security"
    assert finding.severity == "high"
    assert finding.file_path == "src/app.py"
    assert finding.evidence == "eval(value)"

    call = spy.calls[0]
    command = list(call["command"])
    assert command[:2] == ["semgrep", "scan"]
    assert command[command.index("--config") + 1] == SEMGREP_CONFIG_PATH
    for flag in ("--no-rewrite-rule-ids", "--metrics=off", "--disable-version-check"):
        assert flag in command
    assert "--disable-nosem" in command
    assert "--no-git-ignore" in command
    assert command[-1] == "/workspace"
    assert call["network"] == "none"
    assert call["image"] == settings.SANDBOX_SEMGREP_IMAGE
    assert call["env"] == {"NO_COLOR": "1", "SEMGREP_SEND_METRICS": "off"}
    assert not any(
        ".semgrep" in part or "config" in part for part in command if part.endswith(".yml")
    )


def test_eslint_runs_with_application_config_and_ignores_project_configs(monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy({"eslint": sandbox_result(eslint_json([eslint_entry()]), exit_code=1)})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)

    result = run_spec(ESLINT_SPEC, spy.responses["eslint"].output)

    assert result.status == "completed"
    assert len(result.findings) == 1
    finding = result.findings[0]
    assert finding.analyzer == "eslint"
    assert finding.rule_id == "ESLINT-no-eval"
    assert finding.category == "security"
    assert finding.file_path == "web/app.js"
    assert finding.evidence == "eval(value);"

    call = spy.calls[0]
    command = list(call["command"])
    assert command[:2] == ["eslint", "--no-config-lookup"]
    assert command[command.index("--config") + 1] == ESLINT_CONFIG_PATH
    assert "--no-warn-ignored" in command
    assert command[-1] == "/workspace"
    assert call["network"] == "none"
    assert ESLINT_SPEC.executes_project_code is False
    assert SEMGREP_SPEC.executes_project_code is False


def test_project_analyzer_configs_are_excluded_from_the_archive(monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(
        {
            "semgrep": sandbox_result(semgrep_json([semgrep_result()])),
            "eslint": sandbox_result(eslint_json([eslint_entry()]), exit_code=1),
        }
    )
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)
    sources = [PYTHON_SOURCE, JAVASCRIPT_SOURCE, *CONFIG_SOURCES]
    result = AnalysisResult()

    run_sandbox_analyzers(result, sources=sources, run_id="run-1")

    assert len(spy.calls) == 2
    expected = {"src/app.py", "web/app.js"}
    for call in spy.calls:
        with tarfile.open(fileobj=io.BytesIO(call["archive"].data), mode="r:") as archive:
            assert set(archive.getnames()) == expected
        assert call["archive"].analyzer_configs_excluded == len(CONFIG_SOURCES)
    assert any(
        warning["analyzer"] == "sandbox"
        and warning["code"] == "archive"
        and "5 configuration(s)" in warning["message"]
        for warning in result.warnings
    )
    assert not any("pwned" in finding.rule_id.lower() for finding in result.findings)


def test_analyzer_timeout_is_reported(monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy({"semgrep": sandbox_result("", exit_code=None, timed_out=True, cleaned=True)})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)

    result = run_spec(SEMGREP_SPEC, "")

    assert result.status == "failed"
    assert result.reason == "analyzer_timeout"
    assert result.timed_out is True
    assert result.duration_ms == 120
    assert result.warnings[0]["code"] == "analyzer_timeout"


def test_truncated_json_output_is_reported_without_crashing(monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch)
    truncated_output = '{"results": [{"check_id": "codepulse.python.eval-exec"' + TRUNCATION_MARKER
    spy = SandboxSpy({"semgrep": sandbox_result(truncated_output)})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)

    result = run_spec(SEMGREP_SPEC, truncated_output)

    assert result.status == "failed"
    assert result.reason == "output_truncated"
    assert result.truncated is True
    assert result.warnings[0]["code"] == "output_truncated"


def test_invalid_json_output_is_reported(monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy({"eslint": sandbox_result("not json")})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)

    result = run_spec(ESLINT_SPEC, "not json")

    assert result.status == "failed"
    assert result.reason == "invalid_output"
    assert result.warnings[0]["code"] == "invalid_output"


def test_sandbox_missing_marks_the_analyzer_unavailable(monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch, available=False, reason="image_missing")
    spy = SandboxSpy()
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)

    result = run_spec(SEMGREP_SPEC, "")

    assert result.status == "unavailable"
    assert result.reason == "image_missing"
    assert result.warnings[0]["code"] == "analyzer_unavailable"
    assert spy.calls == []


def test_docker_failure_is_reported(monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy({"semgrep": sandbox_result("", exit_code=125, docker_error=True)})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)

    result = run_spec(SEMGREP_SPEC, "")

    assert result.status == "failed"
    assert result.reason == "sandbox_unavailable"
    assert result.warnings[0]["code"] == "sandbox_unavailable"


@pytest.mark.parametrize(
    "path",
    [
        "/etc/passwd",
        "/workspace/../etc/passwd",
        "../outside.py",
        "~/outside.py",
        "src/missing.py",
        "/workspace/.semgrep.yml",
    ],
)
def test_finding_paths_outside_the_project_are_rejected(path, monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch)
    payload = semgrep_json([semgrep_result(path=path)])
    spy = SandboxSpy({"semgrep": sandbox_result(payload)})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)

    result = run_spec(SEMGREP_SPEC, payload)

    assert result.status == "completed"
    assert result.findings == []


def test_eslint_paths_are_normalized_and_config_files_ignored(monkeypatch):
    configure_external(monkeypatch, semgrep=False)
    stub_image_status(monkeypatch)
    payload = eslint_json(
        [
            eslint_entry(path="\\workspace\\web\\app.js"),
            eslint_entry(path="/workspace/eslint.config.js"),
            eslint_entry(path="/workspace/package.json"),
        ]
    )
    spy = SandboxSpy({"eslint": sandbox_result(payload, exit_code=1)})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)

    result = run_spec(ESLINT_SPEC, payload)

    assert [finding.file_path for finding in result.findings] == ["web/app.js"]


def test_secrets_are_masked_in_messages_evidence_and_remediation(monkeypatch):
    configure_external(monkeypatch, eslint=False)
    stub_image_status(monkeypatch)
    secret = "ghp_0123456789abcdefghijABCDEFGHIJ"  # pragma: allowlist secret
    payload = semgrep_json(
        [
            semgrep_result(
                message=f"Jeton détecté : {secret}",
                remediation="Rotation du mot de passe password=SuperSecretValue123",
            )
        ]
    )
    sources = [
        ProjectSource(
            path="src/app.py",
            language="python",
            content=f'TOKEN = "{secret}"\neval("1")\n',
        )
    ]
    spy = SandboxSpy({"semgrep": sandbox_result(payload)})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)

    result = run_spec(SEMGREP_SPEC, payload, sources=sources)

    finding = result.findings[0]
    assert secret not in finding.message
    assert secret not in finding.evidence
    assert "SuperSecretValue123" not in finding.remediation
    assert secret not in json.dumps(finding.metadata)
    assert "***" in finding.message


def test_eslint_secrets_in_messages_are_masked(monkeypatch):
    configure_external(monkeypatch, semgrep=False)
    stub_image_status(monkeypatch)
    secret = "AKIAIOSFODNN7EXAMPLE"  # pragma: allowlist secret
    payload = eslint_json([eslint_entry(message=f"Clé exposée {secret}")])
    spy = SandboxSpy({"eslint": sandbox_result(payload, exit_code=1)})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)

    result = run_spec(ESLINT_SPEC, payload)

    assert secret not in result.findings[0].message
    assert "***" in result.findings[0].message


def test_findings_are_capped_and_marked_truncated(monkeypatch):
    configure_external(monkeypatch, eslint=False)
    stub_image_status(monkeypatch)
    payload = semgrep_json([semgrep_result(line=line) for line in range(2, 6)])
    spy = SandboxSpy({"semgrep": sandbox_result(payload)})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)
    result = AnalysisResult()
    external = run_spec(SEMGREP_SPEC, payload, remaining=2)

    merge_external_result(result, SEMGREP_SPEC, external)

    assert len(result.findings) == 2
    assert result.truncated is True
    assert any(warning["code"] == "findings_truncated" for warning in result.warnings)
    assert result.analyzer_status["semgrep"]["truncated"] is True


def test_no_compatible_files_skips_without_running_the_sandbox(monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy()
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)
    sources = [ProjectSource(path="README.md", language="text", content="# doc\n")]
    result = AnalysisResult()

    run_sandbox_analyzers(result, sources=sources, run_id="run-1")

    assert spy.calls == []
    assert result.analyzer_status["semgrep"]["status"] == "skipped"
    assert result.analyzer_status["semgrep"]["reason"] == "no_compatible_files"
    assert result.analyzer_status["eslint"]["status"] == "skipped"


def test_semgrep_errors_become_a_non_blocking_warning(monkeypatch):
    configure_external(monkeypatch, eslint=False)
    stub_image_status(monkeypatch)
    payload = semgrep_json([], errors=[{"message": "parse error"}])
    spy = SandboxSpy({"semgrep": sandbox_result(payload)})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)

    result = run_spec(SEMGREP_SPEC, payload)

    assert result.status == "completed"
    assert result.findings == []
    assert result.warnings[0]["code"] == "tool_errors"


@pytest.mark.django_db
def test_unavailable_analyzers_do_not_fail_the_analysis(user, monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch, available=False, reason="sandbox_disabled")
    spy = SandboxSpy()
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)
    project = make_project(
        user,
        [
            make_source("app.py", "eval('1 + 1')\n"),
            make_source("app.js", "eval('1 + 1');\n"),
        ],
    )
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert run.status == "completed"
    assert run.analyzer_status["semgrep"]["status"] == "unavailable"
    assert run.analyzer_status["semgrep"]["reason"] == "sandbox_disabled"
    assert run.analyzer_status["eslint"]["status"] == "unavailable"
    assert run.findings_count >= 1
    assert spy.calls == []


def test_explicit_spec_selection_limits_external_analyzers(monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy({"semgrep": sandbox_result(semgrep_json([]))})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)
    result = AnalysisResult()

    run_sandbox_analyzers(
        result,
        sources=[PYTHON_SOURCE, JAVASCRIPT_SOURCE],
        run_id="run-1",
        specs=[SEMGREP_SPEC],
    )

    assert set(result.analyzer_status) == {"semgrep"}
    assert result.analyzer_status["semgrep"]["status"] == "completed"
    assert spy.calls and all(call["command"][0] == "semgrep" for call in spy.calls)


@pytest.mark.django_db
def test_external_findings_are_persisted_and_isolated_between_users(user, other_user, monkeypatch):
    configure_external(monkeypatch)
    stub_image_status(monkeypatch)
    spy = SandboxSpy(
        {
            "semgrep": sandbox_result(semgrep_json([semgrep_result()])),
            "eslint": sandbox_result(eslint_json([eslint_entry()]), exit_code=1),
        }
    )
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)
    project = make_project(
        user,
        [
            make_source("src/app.py", "def run(value):\n    eval(value)\n"),
            make_source("web/app.js", "function run(value) {\n  eval(value);\n}\n"),
        ],
    )
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert run.analyzer_status["semgrep"]["status"] == "completed"
    assert run.analyzer_status["semgrep"]["sandboxed"] is True
    assert run.analyzer_status["semgrep"]["executes_project_code"] is False
    assert run.analyzer_status["eslint"]["status"] == "completed"
    assert run.analyzer_status["eslint"]["sandboxed"] is True

    owner = APIClient()
    owner.force_authenticate(user)
    findings_response = owner.get(f"/api/projects/{project.id}/findings/")
    assert findings_response.status_code == 200
    results = findings_response.json()["results"]
    analyzers = {finding["analyzer"] for finding in results}
    assert {"semgrep", "eslint"} <= analyzers

    stranger = APIClient()
    stranger.force_authenticate(other_user)
    assert stranger.get(f"/api/projects/{project.id}/findings/").status_code == 404
    for finding in results:
        assert stranger.get(f"/api/findings/{finding['id']}/").status_code == 404


def test_warning_deduplication(monkeypatch):
    configure_external(monkeypatch, semgrep=False)
    stub_image_status(monkeypatch)
    spy = SandboxSpy({"eslint": sandbox_result(eslint_json([]))})
    monkeypatch.setattr(sandbox_analyzers, "run_sandbox_command", spy)
    result = AnalysisResult()
    warning = {"analyzer": "sandbox", "code": "archive", "message": "doublon"}

    sandbox_analyzers._add_warnings(result, [warning, warning])

    assert result.warnings == [warning]


def test_merge_reports_duration_and_scanned_paths():
    result = AnalysisResult()
    external = SandboxAnalyzerResult(
        status="completed",
        findings=[],
        scanned_paths=["src/app.py"],
        duration_ms=250,
    )

    merge_external_result(result, SEMGREP_SPEC, external)

    assert result.files_scanned == 1
    assert result.duration_ms == 250
    assert result.analyzer_status["semgrep"]["duration_ms"] == 250
    assert result.analyzer_status["semgrep"]["files_scanned"] == 1
