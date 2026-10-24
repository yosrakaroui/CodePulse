from django.conf import settings

from analysis.services.analyzers.javascript import JavaScriptAnalyzer
from analysis.services.analyzers.python_ast import PythonAstAnalyzer
from analysis.services.analyzers.radon_metrics import RadonAnalyzer
from analysis.services.analyzers.secrets import SecretsAnalyzer
from analysis.services.runner import run_analysis
from projects.services.sources import ProjectSource

AWS_EXAMPLE_KEY = "AKIAIOSFODNN7EXAMPLE"


def python_source(content: str = 'eval("1 + 1")\n') -> ProjectSource:
    return ProjectSource(path="app.py", language="python", content=content)


def javascript_source(content: str = 'eval("1 + 1");\n') -> ProjectSource:
    return ProjectSource(path="app.js", language="javascript", content=content)


def test_all_enabled_analyzers_are_reported():
    result = run_analysis(
        [
            python_source(f'KEY = "{AWS_EXAMPLE_KEY}"\neval("1 + 1")\n'),
            javascript_source(),
        ]
    )

    assert set(result.analyzer_status) == {
        "detect_secrets",
        "python_ast",
        "javascript",
        "radon",
    }
    assert result.all_failed is False
    assert result.files_scanned == 2
    assert sum(result.severity_counts.values()) == len(result.findings)
    assert any(finding.analyzer == "detect_secrets" for finding in result.findings)
    assert any(finding.analyzer == "python_ast" for finding in result.findings)
    assert any(finding.analyzer == "javascript" for finding in result.findings)


def test_global_finding_limit_skips_remaining_analyzers(monkeypatch):
    monkeypatch.setattr(settings, "ANALYSIS_MAX_FINDINGS", 1)
    result = run_analysis([python_source(f'API_KEY = "{AWS_EXAMPLE_KEY}"\neval("1 + 1")\n')])

    assert len(result.findings) == 1
    assert result.truncated is True
    assert any(
        status["status"] == "skipped" and status.get("reason") == "limit_reached"
        for status in result.analyzer_status.values()
    )


def test_per_file_limit_truncates_results(monkeypatch):
    monkeypatch.setattr(settings, "ANALYSIS_MAX_FINDINGS_PER_FILE", 2)
    code = "\n".join(f'eval("{index}")' for index in range(5))
    result = run_analysis([python_source(code)])

    python_status = result.analyzer_status["python_ast"]
    assert python_status["findings"] == 2
    assert python_status["truncated"] is True
    assert result.truncated is True


def test_one_failed_analyzer_does_not_block_the_others(monkeypatch):
    def fail(self, files, *, max_findings):
        raise RuntimeError("boom secret-value")

    monkeypatch.setattr(PythonAstAnalyzer, "analyze", fail)
    result = run_analysis([python_source(), javascript_source()])

    assert result.analyzer_status["python_ast"]["status"] == "failed"
    assert result.analyzer_status["detect_secrets"]["status"] == "completed"
    assert result.all_failed is False
    text = str(result.warnings)
    assert "boom" not in text
    assert "secret-value" not in text


def test_all_failed_analyzers_are_reported(monkeypatch):
    def fail(self, files, *, max_findings):
        raise RuntimeError("boom")

    monkeypatch.setattr(PythonAstAnalyzer, "analyze", fail)
    monkeypatch.setattr(RadonAnalyzer, "analyze", fail)
    monkeypatch.setattr(JavaScriptAnalyzer, "analyze", fail)
    monkeypatch.setattr(SecretsAnalyzer, "analyze", fail)

    result = run_analysis([python_source(), javascript_source()])

    assert result.all_failed is True
    assert all(status["status"] == "failed" for status in result.analyzer_status.values())


def test_warning_limit_is_enforced(monkeypatch):
    monkeypatch.setattr(settings, "ANALYSIS_MAX_WARNINGS", 1)
    result = run_analysis(
        [
            ProjectSource(path="one.py", language="python", content="def broken(:\n"),
            ProjectSource(path="two.py", language="python", content="def broken(:\n"),
        ]
    )

    assert len(result.warnings) == 1
    assert result.truncated is True


def test_no_enabled_analyzer_is_an_error(monkeypatch):
    monkeypatch.setattr(settings, "ANALYSIS_ENABLED_ANALYZERS", [])
    result = run_analysis([python_source()])

    assert result.analyzer_status == {}
    assert result.all_failed is True
    assert result.findings == []
