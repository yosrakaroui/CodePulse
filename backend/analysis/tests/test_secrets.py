from analysis.services.analyzers.secrets import SecretsAnalyzer
from projects.services.sources import ProjectSource

AWS_EXAMPLE_KEY = "AKIAIOSFODNN7EXAMPLE"


def analyze(*sources: ProjectSource):
    return SecretsAnalyzer().analyze(list(sources), max_findings=100)


def test_detects_an_aws_access_key_without_keeping_it():
    output = analyze(
        ProjectSource(
            path="settings.py",
            language="python",
            content=f'AWS_ACCESS_KEY_ID = "{AWS_EXAMPLE_KEY}"\n',
        )
    )

    assert output.findings
    finding = output.findings[0]
    assert finding.analyzer == "detect_secrets"
    assert finding.category == "secrets"
    assert finding.severity == "high"
    assert finding.sensitive is True
    assert finding.evidence == ""
    for value in (finding.title, finding.message, finding.remediation, str(finding.metadata)):
        assert AWS_EXAMPLE_KEY not in value


def test_clean_file_has_no_secret_finding():
    output = analyze(ProjectSource(path="app.py", language="python", content="print('hello')\n"))

    assert output.findings == []


def test_secrets_are_found_in_each_file():
    output = analyze(
        ProjectSource(
            path="one.py",
            language="python",
            content=f'KEY = "{AWS_EXAMPLE_KEY}"\n',
        ),
        ProjectSource(
            path="two.py",
            language="python",
            content=f'KEY = "{AWS_EXAMPLE_KEY}"\n',
        ),
    )

    assert {finding.file_path for finding in output.findings} == {"one.py", "two.py"}


def test_secret_scan_does_not_modify_the_source_file(tmp_path):
    source = tmp_path / "secret.py"
    content = f'KEY = "{AWS_EXAMPLE_KEY}"\n'
    source.write_text(content, encoding="utf-8")

    analyze(ProjectSource(path="secret.py", language="python", content=source.read_text()))

    assert source.read_text(encoding="utf-8") == content
