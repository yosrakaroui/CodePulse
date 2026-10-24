import pytest

from analysis.services.analyzers.python_ast import PythonAstAnalyzer
from projects.services.sources import ProjectSource


def analyze(code: str, *, max_findings: int = 100):
    return PythonAstAnalyzer().analyze(
        [ProjectSource(path="app.py", language="python", content=code)],
        max_findings=max_findings,
    )


@pytest.mark.parametrize(
    ("code", "rule_id"),
    [
        ('eval("1 + 1")', "PY-EVAL"),
        ('exec("x = 1")', "PY-EXEC"),
        ('__import__("os")', "PY-DYNAMIC-IMPORT"),
        ('import subprocess\nsubprocess.run("ls", shell=True)', "PY-SHELL-TRUE"),
        ('import os\nos.system("ls")', "PY-OS-COMMAND"),
        ('import subprocess\nsubprocess.getoutput("ls")', "PY-SUBPROCESS-SHELL"),
        ('import pickle\npickle.loads(b"x")', "PY-UNSAFE-DESERIALIZATION"),
        ("import yaml\nyaml.load(x)", "PY-YAML-LOAD"),
        ("import requests\nrequests.get(url, verify=False)", "PY-TLS-VERIFY"),
        ("session.verify = False", "PY-TLS-VERIFY"),
        ("import tempfile\ntempfile.mktemp()", "PY-MKTEMP"),
        ('cursor.execute(f"SELECT * FROM t WHERE id={value}")', "PY-SQL-DYNAMIC"),
        ("try:\n    run()\nexcept:\n    pass", "PY-BARE-EXCEPT"),
        ("try:\n    run()\nexcept Exception:\n    pass", "PY-EXCEPT-PASS"),
        ("def f(values=[]):\n    return values", "PY-MUTABLE-DEFAULT"),
    ],
)
def test_python_rules_are_detected(code, rule_id):
    output = analyze(code)

    assert any(finding.rule_id == rule_id for finding in output.findings)
    finding = next(item for item in output.findings if item.rule_id == rule_id)
    assert finding.line_start is not None
    assert finding.file_path == "app.py"


def test_safe_python_code_has_no_findings():
    code = """
import subprocess

import yaml


def add(value=None):
    return value or 0


try:
    subprocess.run(["ls"], check=True)
    yaml.load(payload, Loader=yaml.SafeLoader)
    cursor.execute("SELECT * FROM t WHERE id = %s", [value])
except ValueError:
    pass
"""
    output = analyze(code)

    assert output.findings == []
    assert output.warnings == []


def test_syntax_error_is_a_warning_not_a_finding():
    output = analyze("def broken(:\n    pass\n")

    assert output.findings == []
    assert len(output.warnings) == 1
    warning = output.warnings[0]
    assert warning["code"] == "python_syntax_error"
    assert warning["file_path"] == "app.py"
    assert "broken" not in warning["message"]


def test_global_finding_cap_truncates_python_findings():
    code = "\n".join(f'eval("{index} + 1")' for index in range(5))
    output = analyze(code, max_findings=2)

    assert len(output.findings) == 2
    assert output.truncated is True


def test_secret_in_evidence_is_masked():
    token = "ghp_012345678901234567890123456789012345"
    output = analyze(f"eval(\"token = '{token}'\")")

    finding = next(item for item in output.findings if item.rule_id == "PY-EVAL")
    assert token not in finding.evidence
    assert "***" in finding.evidence


def test_analysis_never_executes_project_code(tmp_path):
    marker = tmp_path / "executed.txt"
    code = f'__import__("pathlib").Path({str(marker)!r}).write_text("pwned")\n'

    output = analyze(code)

    assert any(finding.rule_id == "PY-DYNAMIC-IMPORT" for finding in output.findings)
    assert not marker.exists()
