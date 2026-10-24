from analysis.services.analyzers.radon_metrics import RadonAnalyzer
from projects.services.sources import ProjectSource


def analyze(code: str):
    return RadonAnalyzer().analyze(
        [ProjectSource(path="app.py", language="python", content=code)],
        max_findings=100,
    )


def complex_function(name: str = "complex_function", branches: int = 12) -> str:
    body = "".join(f"    if value == {index}:\n        value += 1\n" for index in range(branches))
    return f"def {name}(value):\n{body}    return value\n"


def test_complex_function_is_flagged():
    output = analyze(complex_function())

    finding = next(item for item in output.findings if item.rule_id == "RADON-COMPLEXITY")
    assert finding.category == "maintainability"
    assert finding.severity in {"medium", "high"}
    assert finding.line_start == 1
    assert finding.metadata["function"] == "complex_function"
    assert finding.metadata["complexity"] > 10


def test_class_method_complexity_is_flagged():
    code = "class Service:\n" + "\n".join(
        "    " + line for line in complex_function("run").splitlines()
    )
    output = analyze(code + "\n")

    finding = next(item for item in output.findings if item.rule_id == "RADON-COMPLEXITY")
    assert finding.metadata["function"] == "run"


def test_simple_python_has_no_quality_findings():
    output = analyze("def add(left, right):\n    return left + right\n")

    assert output.findings == []


def test_low_maintainability_index_is_flagged():
    body = "".join(f"    if value == {index}:\n        value += 1\n" for index in range(150))
    code = f"def enormous(value):\n{body}    return value\n"

    output = analyze(code)
    finding = next(item for item in output.findings if item.rule_id == "RADON-MI")

    assert finding.severity == "high"
    assert finding.metadata["maintainability_index"] < 20


def test_syntax_error_is_reported_without_crashing():
    output = analyze("def broken(:\n    pass\n")

    assert output.findings == []
    assert output.warnings[0]["code"] == "radon_syntax_error"


def test_radon_never_executes_project_code(tmp_path):
    marker = tmp_path / "executed.txt"
    code = f'import pathlib\npathlib.Path({str(marker)!r}).write_text("pwned")\n'

    analyze(code)

    assert not marker.exists()
