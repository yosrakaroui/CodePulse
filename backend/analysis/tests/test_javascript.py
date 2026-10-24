import pytest

from analysis.services.analyzers.javascript import JavaScriptAnalyzer
from projects.services.sources import ProjectSource


def analyze(code: str, *, language: str = "javascript", max_findings: int = 100):
    return JavaScriptAnalyzer().analyze(
        [
            ProjectSource(
                path="app.js" if language == "javascript" else "app.ts",
                language=language,
                content=code,
            )
        ],
        max_findings=max_findings,
    )


@pytest.mark.parametrize(
    ("code", "rule_id"),
    [
        ('eval("1 + 1")', "JS-EVAL"),
        ('new Function("return 1")', "JS-NEW-FUNCTION"),
        ("<div dangerouslySetInnerHTML={{ __html: value }} />", "JS-DANGEROUS-HTML"),
        ("element.innerHTML = value;", "JS-INNERHTML"),
        ("document.write(value);", "JS-DOCUMENT-WRITE"),
        ('element.insertAdjacentHTML("beforeend", value);', "JS-INSERT-HTML"),
        ('child_process.exec("ls");', "JS-CHILD-PROCESS"),
        ('execSync("ls");', "JS-EXEC-SYNC"),
        ("fetch(url, { rejectUnauthorized: false });", "JS-TLS-VERIFY"),
        ('process.env.NODE_TLS_REJECT_UNAUTHORIZED = "0";', "JS-TLS-VERIFY"),
        ("fetch(url, { verify: false });", "JS-TLS-VERIFY"),
        ("db.query(`SELECT * FROM users WHERE id = ${id}`);", "JS-SQL-TEMPLATE"),
    ],
)
def test_javascript_rules_are_detected(code, rule_id):
    output = analyze(code)

    assert any(finding.rule_id == rule_id for finding in output.findings)


def test_safe_javascript_has_no_findings():
    code = """
const value = safeEval("1 + 1");
element.textContent = value;
fetch(url);
"""
    output = analyze(code)

    assert output.findings == []


def test_comment_lines_are_ignored_by_the_heuristic():
    output = analyze("// eval(value)\n")

    assert output.findings == []


def test_typescript_is_supported():
    output = analyze('const value = eval("1 + 1");\n', language="typescript")

    assert output.findings[0].file_path == "app.ts"


def test_javascript_finding_cap():
    code = "\n".join(f'eval("{index}")' for index in range(5))
    output = analyze(code, max_findings=2)

    assert len(output.findings) == 2
    assert output.truncated is True


def test_child_process_exec_sync_is_not_duplicated():
    output = analyze('child_process.execSync("ls");\n')
    rule_ids = {finding.rule_id for finding in output.findings}

    assert rule_ids == {"JS-CHILD-PROCESS"}


def test_javascript_evidence_hides_tokens():
    token = "ghp_012345678901234567890123456789012345"
    output = analyze(f"eval(\"const token = '{token}'\");\n")

    finding = output.findings[0]
    assert token not in finding.evidence
    assert "***" in finding.evidence
