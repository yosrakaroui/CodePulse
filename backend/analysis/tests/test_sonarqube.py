from __future__ import annotations

import base64
import json
import logging
import socket
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import pytest
from django.apps import apps
from django.conf import settings

from analysis.models import AnalysisRun
from analysis.services.analyzers.javascript import JavaScriptAnalyzer
from analysis.services.analyzers.python_ast import PythonAstAnalyzer
from analysis.services.analyzers.radon_metrics import RadonAnalyzer
from analysis.services.analyzers.secrets import SecretsAnalyzer
from analysis.services.execution import execute_analysis_run
from analysis.services.sonarqube import import_sonarqube_issues
from analysis.tests.factories import make_run
from projects.services.sources import ProjectSource
from projects.tests.factories import make_project, make_source

TOKEN = "sqa_test_token_do_not_leak"


def json_reply(payload, *, status=200, headers=None):
    merged = {"Content-Type": "application/json"}
    if headers:
        merged.update(headers)
    return status, merged, json.dumps(payload).encode("utf-8")


class SonarStub:
    def __init__(self):
        self.requests: list[dict] = []
        self.responder = lambda parsed, headers: json_reply({"total": 0, "issues": []})
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_port}"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)

    def _handler(self):
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlsplit(self.path)
                stub.requests.append(
                    {
                        "method": "GET",
                        "path": parsed.path,
                        "query": {
                            name: values[0] for name, values in parse_qs(parsed.query).items()
                        },
                        "authorization": self.headers.get("Authorization", ""),
                        "content_length": int(self.headers.get("Content-Length") or 0),
                    }
                )
                status, headers, body = stub.responder(parsed, self.headers)
                if isinstance(body, str):
                    body = body.encode("utf-8")
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, format, *args):
                return

        return Handler


@pytest.fixture
def sonar_stub():
    stub = SonarStub()
    try:
        yield stub
    finally:
        stub.close()


def configure_sonar(monkeypatch, url: str, **overrides):
    values = {
        "SONARQUBE_ENABLED": True,
        "SONARQUBE_URL": url,
        "SONARQUBE_TOKEN": TOKEN,
        "SONARQUBE_TIMEOUT_SECONDS": 5,
        "SONARQUBE_MAX_ISSUES": 200,
        "SONARQUBE_VERIFY_TLS": True,
        "SONARQUBE_ALLOW_INSECURE_HTTP": True,
    }
    values.update(overrides)
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)


def make_sources() -> list[ProjectSource]:
    return [
        ProjectSource(
            path="src/app.py",
            language="python",
            content="def run():\n    eval('1 + 1')\n    return 1\n",
        ),
        ProjectSource(
            path="web/app.js",
            language="javascript",
            content="const value = 1;\n",
        ),
    ]


def issue(
    *,
    key: str = "issue-1",
    rule: str = "python:S1481",
    component: str = "my-project:src/app.py",
    line: int | None = 2,
    severity: str = "MAJOR",
    issue_type: str = "CODE_SMELL",
    message: str = "Unused local variable.",
) -> dict:
    payload = {
        "key": key,
        "issueKey": key,
        "rule": rule,
        "component": component,
        "severity": severity,
        "type": issue_type,
        "message": message,
        "status": "OPEN",
    }
    if line is not None:
        payload["line"] = line
    return payload


def test_disabled_integration_returns_none(sonar_stub):
    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result is None
    assert sonar_stub.requests == []


def test_missing_project_key_skips_without_request(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)

    result = import_sonarqube_issues(project_key="  ", sources=make_sources(), remaining=10)

    assert result.status == "skipped"
    assert result.reason == "project_key_missing"
    assert result.warnings == []
    assert sonar_stub.requests == []


def test_missing_url_is_reported(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, "")

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "skipped"
    assert result.reason == "url_missing"
    assert result.warnings[0]["code"] == "not_configured"
    assert sonar_stub.requests == []


@pytest.mark.parametrize(
    "url",
    [
        "ftp://sonar.example.com",
        "https://user:pass@sonar.example.com",
        "https://sonar.example.com/path?branch=main",
        "https://sonar.example.com/#fragment",
        "https://",
        "not-a-url",
        "https://sonar.example.com/../admin",
    ],
)
def test_invalid_urls_are_rejected(url, sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, url)

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "skipped"
    assert result.reason == "url_invalid"
    assert sonar_stub.requests == []


def test_plain_http_is_refused_without_explicit_opt_in(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url, SONARQUBE_ALLOW_INSECURE_HTTP=False)

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "skipped"
    assert result.reason == "insecure_http_refused"
    assert sonar_stub.requests == []


def test_import_maps_issues_filters_paths_and_uses_basic_auth(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    issues = [
        issue(
            key="v1",
            rule="python:S3649",
            issue_type="VULNERABILITY",
            severity="BLOCKER",
            line=2,
        ),
        issue(
            key="b1",
            rule="python:S1192",
            issue_type="BUG",
            severity="CRITICAL",
            line=1,
        ),
        issue(
            key="s1",
            rule="javascript:S1854",
            component="my-project:web/app.js",
            issue_type="CODE_SMELL",
            severity="MINOR",
            line=1,
        ),
        issue(key="unknown", component="my-project:missing.py"),
        issue(key="other", component="another-project:src/app.py"),
    ]
    sonar_stub.responder = lambda parsed, headers: json_reply(
        {"total": len(issues), "issues": issues}
    )

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "completed"
    assert result.reason == ""
    assert result.pages == 1
    assert result.total_issues == 5
    assert result.ignored_components == 2
    assert len(result.findings) == 3

    by_rule = {finding.rule_id: finding for finding in result.findings}
    vulnerability = by_rule["SONAR-python:S3649"]
    assert vulnerability.analyzer == "sonarqube"
    assert vulnerability.category == "security"
    assert vulnerability.severity == "critical"
    assert vulnerability.file_path == "src/app.py"
    assert vulnerability.line_start == 2
    assert vulnerability.evidence == "eval('1 + 1')"
    assert vulnerability.metadata["issue_key"] == "v1"
    assert vulnerability.metadata["source"] == "sonarqube"

    bug = by_rule["SONAR-python:S1192"]
    assert bug.category == "reliability"
    assert bug.severity == "high"

    smell = by_rule["SONAR-javascript:S1854"]
    assert smell.category == "maintainability"
    assert smell.severity == "low"

    assert any(warning["code"] == "unknown_components" for warning in result.warnings)

    request = sonar_stub.requests[0]
    assert request["method"] == "GET"
    assert request["path"] == "/api/issues/search"
    assert request["query"] == {
        "componentKeys": "my-project",
        "resolved": "false",
        "p": "1",
        "ps": "100",
    }
    expected = base64.b64encode(f"{TOKEN}:".encode()).decode("ascii")
    assert request["authorization"] == f"Basic {expected}"
    assert request["content_length"] == 0
    assert TOKEN not in repr(result)
    assert TOKEN not in str(result.warnings)


def test_anonymous_access_omits_authorization(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url, SONARQUBE_TOKEN="")
    issues = [issue(key="one", line=1)]
    sonar_stub.responder = lambda parsed, headers: json_reply({"total": 1, "issues": issues})

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "completed"
    assert sonar_stub.requests[0]["authorization"] == ""


def test_maps_mqr_impacts_and_text_range(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    mqr_issue = {
        "key": "mqr-1",
        "rule": "python:S1234",
        "component": "my-project:src/app.py",
        "message": "Issue from MQR mode.",
        "impacts": [{"softwareQuality": "SECURITY", "severity": "HIGH"}],
        "textRange": {"startLine": 3, "endLine": 3, "startOffset": 4, "endOffset": 10},
    }
    sonar_stub.responder = lambda parsed, headers: json_reply({"total": 1, "issues": [mqr_issue]})

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    finding = result.findings[0]
    assert finding.category == "security"
    assert finding.severity == "high"
    assert finding.line_start == 3
    assert finding.line_end == 3
    assert finding.column_start == 5
    assert finding.evidence == "return 1"


def test_pagination_follows_reported_total(sonar_stub, monkeypatch):
    monkeypatch.setattr("analysis.services.sonarqube.PAGE_SIZE", 2)
    configure_sonar(monkeypatch, sonar_stub.url)
    all_issues = [
        issue(key=f"i{index}", rule=f"python:S{1000 + index}", line=1) for index in range(5)
    ]

    def responder(parsed, headers):
        page = int(parse_qs(parsed.query)["p"][0])
        start = (page - 1) * 2
        return json_reply({"total": 5, "issues": all_issues[start : start + 2]})

    sonar_stub.responder = responder
    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "completed"
    assert len(result.findings) == 5
    assert result.pages == 3
    assert [request["query"]["p"] for request in sonar_stub.requests] == ["1", "2", "3"]


def test_max_issues_caps_import_and_marks_truncated(sonar_stub, monkeypatch):
    monkeypatch.setattr("analysis.services.sonarqube.PAGE_SIZE", 2)
    configure_sonar(monkeypatch, sonar_stub.url, SONARQUBE_MAX_ISSUES=3)
    all_issues = [
        issue(key=f"i{index}", rule=f"python:S{1000 + index}", line=1) for index in range(5)
    ]

    def responder(parsed, headers):
        page = int(parse_qs(parsed.query)["p"][0])
        start = (page - 1) * 2
        return json_reply({"total": 5, "issues": all_issues[start : start + 2]})

    sonar_stub.responder = responder
    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "completed"
    assert len(result.findings) == 3
    assert result.truncated is True
    assert any(warning["code"] == "findings_truncated" for warning in result.warnings)


def test_remaining_budget_truncates_import(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    issues = [issue(key=f"i{index}", line=1) for index in range(3)]
    sonar_stub.responder = lambda parsed, headers: json_reply({"total": 3, "issues": issues})

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=1)

    assert result.status == "completed"
    assert len(result.findings) == 1
    assert result.truncated is True


def test_per_file_limit_applies_to_imported_issues(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    monkeypatch.setattr(settings, "ANALYSIS_MAX_FINDINGS_PER_FILE", 1)
    issues = [
        issue(key="one", line=1),
        issue(key="two", line=2),
        issue(key="three", component="my-project:web/app.js", line=1),
    ]
    sonar_stub.responder = lambda parsed, headers: json_reply({"total": 3, "issues": issues})

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    paths = [finding.file_path for finding in result.findings]
    assert paths.count("src/app.py") == 1
    assert paths.count("web/app.js") == 1
    assert result.truncated is True


@pytest.mark.parametrize("status_code", [401, 403])
def test_authorization_errors_are_reported_without_secrets(status_code, sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    sonar_stub.responder = lambda parsed, headers: (
        status_code,
        {"Content-Type": "text/plain"},
        f"denied {TOKEN}".encode(),
    )

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "failed"
    assert result.reason == "unauthorized"
    assert result.findings == []
    assert result.warnings[0]["code"] == "unauthorized"
    assert TOKEN not in str(result.warnings)
    assert TOKEN not in repr(result)


def test_server_error_is_generic(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    sonar_stub.responder = lambda parsed, headers: (
        500,
        {"Content-Type": "text/plain"},
        f"stack trace {TOKEN}".encode(),
    )

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "failed"
    assert result.reason == "http_error"
    assert result.warnings[0]["code"] == "http_error"
    assert "stack trace" not in str(result.warnings)
    assert TOKEN not in str(result.warnings)


def test_redirects_are_refused(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    sonar_stub.responder = lambda parsed, headers: (
        302,
        {"Location": "https://evil.example.com/"},
        b"",
    )

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "failed"
    assert result.reason == "redirect_refused"
    assert len(sonar_stub.requests) == 1


def test_invalid_json_is_rejected(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    sonar_stub.responder = lambda parsed, headers: (
        200,
        {"Content-Type": "application/json"},
        b"not json",
    )

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "failed"
    assert result.reason == "invalid_response"


def test_invalid_payload_shape_is_rejected(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    sonar_stub.responder = lambda parsed, headers: json_reply({"issues": "nope"})

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "failed"
    assert result.reason == "invalid_response"


def test_oversized_response_is_rejected(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    monkeypatch.setattr("analysis.services.sonarqube.MAX_RESPONSE_BYTES", 32)
    sonar_stub.responder = lambda parsed, headers: json_reply(
        {"total": 0, "issues": [], "padding": "x" * 100}
    )

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "failed"
    assert result.reason == "response_too_large"


def test_unreachable_server_is_reported(monkeypatch):
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    configure_sonar(monkeypatch, f"http://127.0.0.1:{port}", SONARQUBE_TIMEOUT_SECONDS=1)

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "failed"
    assert result.reason == "unreachable"


def test_timeout_is_reported(sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url, SONARQUBE_TIMEOUT_SECONDS=1)

    def slow(parsed, headers):
        time.sleep(2.5)
        return json_reply({"total": 0, "issues": []})

    sonar_stub.responder = slow
    started = time.monotonic()

    result = import_sonarqube_issues(project_key="my-project", sources=make_sources(), remaining=10)

    assert result.status == "failed"
    assert result.reason == "timeout"
    assert time.monotonic() - started < 2.2


def test_unexpected_errors_are_hidden(sonar_stub, monkeypatch, caplog):
    configure_sonar(monkeypatch, sonar_stub.url)

    def explode(*args, **kwargs):
        raise RuntimeError(f"boom {TOKEN}")

    monkeypatch.setattr("analysis.services.sonarqube._fetch_page", explode)

    with caplog.at_level(logging.ERROR, logger="codepulse.analysis"):
        result = import_sonarqube_issues(
            project_key="my-project", sources=make_sources(), remaining=10
        )

    assert result.status == "failed"
    assert result.reason == "internal_error"
    assert result.warnings[0]["code"] == "internal_error"
    assert "boom" not in str(result.warnings)
    assert TOKEN not in str(result.warnings)
    assert TOKEN not in caplog.text


def set_project_key(project, key: str) -> None:
    Project = apps.get_model("projects", "Project")
    Project.objects.filter(id=project.id).update(sonarqube_project_key=key)


@pytest.mark.django_db
def test_run_imports_sonarqube_findings(user, sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    project = make_project(user, [make_source("app.py", 'eval("1 + 1")\n')])
    set_project_key(project, "my-project")
    sonar_stub.responder = lambda parsed, headers: json_reply(
        {
            "total": 1,
            "issues": [
                issue(
                    key="s1",
                    rule="python:S3649",
                    component="my-project:app.py",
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
    assert run.status == AnalysisRun.Status.COMPLETED
    assert run.analyzer_status["sonarqube"]["status"] == "completed"
    assert run.analyzer_status["sonarqube"]["findings"] == 1
    assert run.analyzer_status["sonarqube"]["files_scanned"] == 0
    assert run.severity_counts["high"] >= 2
    assert run.findings_count >= 2
    assert run.files_scanned == 1

    Finding = apps.get_model("findings", "Finding")
    sonar_finding = Finding.objects.get(analysis_run_id=run.id, analyzer="sonarqube")
    assert sonar_finding.rule_id == "SONAR-python:S3649"
    assert sonar_finding.metadata["issue_key"] == "s1"
    assert TOKEN not in str(run.analyzer_status)
    assert TOKEN not in str(run.warnings)
    assert TOKEN not in str(sonar_finding.metadata)
    assert TOKEN not in str(sonar_finding.message)


@pytest.mark.django_db
def test_sonarqube_failure_does_not_block_builtin_analysis(user, sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    project = make_project(user, [make_source("app.py", 'eval("1 + 1")\n')])
    set_project_key(project, "my-project")
    sonar_stub.responder = lambda parsed, headers: (
        500,
        {"Content-Type": "text/plain"},
        b"server exploded",
    )
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert run.status == AnalysisRun.Status.COMPLETED
    assert run.analyzer_status["sonarqube"]["status"] == "failed"
    assert run.findings_count >= 1
    assert any(
        warning["analyzer"] == "sonarqube" and warning["code"] == "http_error"
        for warning in run.warnings
    )
    assert "server exploded" not in str(run.warnings)


@pytest.mark.django_db
def test_sonarqube_can_complete_a_run_when_builtin_analyzers_fail(user, sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)

    def fail(self, files, *, max_findings):
        raise RuntimeError("boom")

    for analyzer in (PythonAstAnalyzer, JavaScriptAnalyzer, RadonAnalyzer, SecretsAnalyzer):
        monkeypatch.setattr(analyzer, "analyze", fail)

    project = make_project(
        user,
        [
            make_source("app.py", "print('ok')\n"),
            make_source("app.js", "const value = 1;\n"),
        ],
    )
    set_project_key(project, "my-project")
    sonar_stub.responder = lambda parsed, headers: json_reply(
        {
            "total": 1,
            "issues": [
                issue(
                    key="s1",
                    rule="python:S3649",
                    component="my-project:app.py",
                    line=1,
                )
            ],
        }
    )
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert run.status == AnalysisRun.Status.COMPLETED
    assert run.findings_count == 1
    assert run.files_scanned == 0
    assert run.analyzer_status["sonarqube"]["status"] == "completed"
    assert all(
        status["status"] == "failed"
        for name, status in run.analyzer_status.items()
        if name != "sonarqube"
    )


@pytest.mark.django_db
def test_disabled_integration_adds_no_analyzer_status(user):
    project = make_project(user, [make_source("app.py", "print('ok')\n")])
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert "sonarqube" not in run.analyzer_status


@pytest.mark.django_db
def test_project_without_key_records_a_skip_without_warning(user, sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    project = make_project(user, [make_source("app.py", "print('ok')\n")])
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert run.analyzer_status["sonarqube"]["status"] == "skipped"
    assert run.analyzer_status["sonarqube"]["reason"] == "project_key_missing"
    assert sonar_stub.requests == []
    assert not any(warning["analyzer"] == "sonarqube" for warning in run.warnings)


@pytest.mark.django_db
def test_sonarqube_warnings_respect_the_global_limit(user, sonar_stub, monkeypatch):
    configure_sonar(monkeypatch, sonar_stub.url)
    monkeypatch.setattr(settings, "ANALYSIS_MAX_WARNINGS", 0)
    project = make_project(user, [make_source("app.py", "print('ok')\n")])
    set_project_key(project, "my-project")
    sonar_stub.responder = lambda parsed, headers: (
        500,
        {"Content-Type": "text/plain"},
        b"boom",
    )
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert run.warnings == []
    assert run.truncated is True
    assert run.analyzer_status["sonarqube"]["warnings"] == 0
    assert run.analyzer_status["sonarqube"]["truncated"] is True
