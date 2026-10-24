from decimal import Decimal

from django.conf import settings

from testing.services.results import parse_test_results, sanitize_output

AWS_KEY = "AKIAIOSFODNN7EXAMPLE"
SETTINGS_SECRET = "settings-secret-value-for-test"


def parse(framework, output, *, exit_code=0, timed_out=False):
    return parse_test_results(
        framework,
        output=output,
        exit_code=exit_code,
        timed_out=timed_out,
    )


def test_pytest_summary_counts():
    result = parse(
        "pytest",
        "..F.\n1 failed, 2 passed, 1 skipped in 0.12s\n",
        exit_code=1,
    )

    assert (result.total, result.passed, result.failed, result.skipped) == (4, 2, 1, 1)
    assert result.error_code == "tests_failed"
    assert result.has_failures


def test_pytest_coverage_only_from_real_report():
    result = parse(
        "pytest",
        "TOTAL                               10      0   100%\n2 passed in 0.10s\n",
    )

    assert result.coverage_percent == Decimal("100.00")
    assert result.error_code == ""


def test_pytest_without_coverage_report_has_no_coverage():
    result = parse("pytest", "2 passed in 0.10s\n")

    assert result.coverage_percent is None


def test_pytest_no_tests():
    result = parse("pytest", "no tests ran in 0.01s\n", exit_code=5)

    assert result.error_code == "no_tests"
    assert result.total == 0


def test_pytest_missing_framework():
    result = parse("pytest", "/usr/local/bin/python: No module named pytest\n", exit_code=1)

    assert result.error_code == "test_framework_unavailable"


def test_jest_summary_counts():
    result = parse(
        "jest",
        "Tests:       1 failed, 2 passed, 3 total\nTest Suites: 1 failed, 1 total\n",
        exit_code=1,
    )

    assert (result.total, result.passed, result.failed) == (3, 2, 1)
    assert result.error_code == "tests_failed"


def test_vitest_summary_counts():
    result = parse(
        "vitest",
        "\n Tests  1 failed | 2 passed (3)\n      Tests  3 total\n",
        exit_code=1,
    )

    assert (result.total, result.passed, result.failed) == (3, 2, 1)
    assert result.error_code == "tests_failed"


def test_vitest_missing_framework():
    result = parse("vitest", "/bin/sh: 1: vitest: not found\n", exit_code=127)

    assert result.error_code == "test_framework_unavailable"


def test_timeout_has_priority():
    result = parse("pytest", "1 passed in 0.10s\n", exit_code=None, timed_out=True)

    assert result.error_code == "test_timeout"
    assert result.error_message


def test_sandbox_setup_failure_is_detected():
    result = parse(
        "pytest",
        "[codepulse:workspace-error] extraction failed\n",
        exit_code=97,
    )

    assert result.error_code == "sandbox_setup_failed"


def test_oom_is_detected():
    result = parse("pytest", "Killed\n", exit_code=137)

    assert result.error_code == "sandbox_oom"


def test_nonzero_without_counts_is_reported_as_no_tests():
    result = parse("pytest", "Segmentation fault\n", exit_code=139)

    assert result.error_code == "no_tests"


def test_masking_removes_secrets(monkeypatch):
    monkeypatch.setattr(settings, "SECRET_KEY", SETTINGS_SECRET)
    output = (
        f"AWS_ACCESS_KEY_ID={AWS_KEY}\n"
        f"password=hunter2-value\n"
        f"mon secret est {SETTINGS_SECRET}\n"
        "Authorization: Bearer abcdefghijklmnop\n"
        "postgres://user:pass@db:5432/app\n"
    )

    cleaned, truncated = sanitize_output(output)

    assert not truncated
    assert AWS_KEY not in cleaned
    assert "hunter2-value" not in cleaned
    assert SETTINGS_SECRET not in cleaned
    assert "abcdefghijklmnop" not in cleaned
    assert "user:pass@" not in cleaned
    assert "masqu" in cleaned


def test_output_is_truncated(monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_LOG_MAX_CHARS", 1000)

    cleaned, truncated = sanitize_output("x" * 5000)

    assert truncated
    assert len(cleaned) <= 1000 + len("\n[codepulse:sortie-tronquée]")
    assert cleaned.endswith("[codepulse:sortie-tronquée]")
