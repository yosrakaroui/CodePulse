import pytest
from django.conf import settings

from projects.tests.factories import make_project, make_source, set_import_status
from testing.models import TestRun
from testing.services.exceptions import SourcePackagingError
from testing.services.execution import execute_test_run
from testing.tests.factories import make_test_run
from testing.tests.helpers import DUMMY_ARCHIVE, sandbox_result

pytestmark = pytest.mark.django_db


def make_run(user, files=None, *, framework="pytest", status=TestRun.Status.PENDING):
    files = files or [make_source("tests/test_app.py", "def test_ok():\n    assert True\n")]
    project = make_project(user, files)
    return make_test_run(project, user, framework=framework, status=status)


def patch_archive(monkeypatch):
    monkeypatch.setattr(
        "testing.services.execution.build_source_archive",
        lambda project: DUMMY_ARCHIVE,
    )


def test_successful_run_stores_counts_and_output(user, monkeypatch):
    run = make_run(user)
    patch_archive(monkeypatch)
    monkeypatch.setattr(
        "testing.services.execution.run_in_sandbox",
        lambda *args, **kwargs: sandbox_result(
            output="2 passed in 0.12s\n",
            exit_code=0,
        ),
    )

    status = execute_test_run(str(run.id))

    run.refresh_from_db()
    assert status == TestRun.Status.COMPLETED
    assert run.status == TestRun.Status.COMPLETED
    assert run.total == 2
    assert run.passed == 2
    assert run.failed == 0
    assert run.exit_code == 0
    assert run.duration_ms == 123
    assert run.error_code == ""
    assert "2 passed" in run.output


def test_failing_tests_are_completed_with_failures(user, monkeypatch):
    run = make_run(user)
    patch_archive(monkeypatch)
    monkeypatch.setattr(
        "testing.services.execution.run_in_sandbox",
        lambda *args, **kwargs: sandbox_result(
            output="1 failed, 1 passed in 0.12s\n",
            exit_code=1,
        ),
    )

    status = execute_test_run(str(run.id))

    run.refresh_from_db()
    assert status == TestRun.Status.COMPLETED
    assert (run.total, run.passed, run.failed) == (2, 1, 1)
    assert run.error_code == "tests_failed"


def test_timeout_marks_run_failed(user, monkeypatch):
    run = make_run(user)
    patch_archive(monkeypatch)
    monkeypatch.setattr(
        "testing.services.execution.run_in_sandbox",
        lambda *args, **kwargs: sandbox_result(
            exit_code=None,
            timed_out=True,
            output="",
        ),
    )

    status = execute_test_run(str(run.id))

    run.refresh_from_db()
    assert status == TestRun.Status.FAILED
    assert run.timed_out is True
    assert run.error_code == "test_timeout"


def test_sandbox_unavailable_marks_run_failed(user, monkeypatch):
    from testing.services.exceptions import SandboxUnavailable

    run = make_run(user)
    patch_archive(monkeypatch)

    def unavailable(*args, **kwargs):
        raise SandboxUnavailable("Docker indisponible")

    monkeypatch.setattr("testing.services.execution.run_in_sandbox", unavailable)

    status = execute_test_run(str(run.id))

    run.refresh_from_db()
    assert status == TestRun.Status.FAILED
    assert run.error_code == "sandbox_unavailable"


def test_packaging_error_marks_run_failed(user, monkeypatch):
    run = make_run(user)

    def too_large(project):
        raise SourcePackagingError("Trop gros", code="project_too_large")

    monkeypatch.setattr("testing.services.execution.build_source_archive", too_large)

    status = execute_test_run(str(run.id))

    run.refresh_from_db()
    assert status == TestRun.Status.FAILED
    assert run.error_code == "project_too_large"


def test_docker_error_is_not_reported_as_test_result(user, monkeypatch):
    run = make_run(user)
    patch_archive(monkeypatch)
    monkeypatch.setattr(
        "testing.services.execution.run_in_sandbox",
        lambda *args, **kwargs: sandbox_result(
            exit_code=125,
            output="",
            stderr="docker: Error response from daemon: driver failed; password=hunter2",
            docker_error=True,
        ),
    )

    status = execute_test_run(str(run.id))

    run.refresh_from_db()
    assert status == TestRun.Status.FAILED
    assert run.error_code == "sandbox_setup_failed"
    assert "hunter2" not in run.output


def test_output_is_masked_before_storage(user, monkeypatch):
    monkeypatch.setattr(settings, "SECRET_KEY", "configured-secret-value")
    run = make_run(user)
    patch_archive(monkeypatch)
    monkeypatch.setattr(
        "testing.services.execution.run_in_sandbox",
        lambda *args, **kwargs: sandbox_result(
            output=(
                "1 passed in 0.10s\n"
                "token=super-secret-token\n"
                "configured-secret-value\n"
                "AKIAIOSFODNN7EXAMPLE\n"
            ),
        ),
    )

    execute_test_run(str(run.id))

    run.refresh_from_db()
    assert "super-secret-token" not in run.output
    assert "configured-secret-value" not in run.output
    assert "AKIAIOSFODNN7EXAMPLE" not in run.output
    assert "masqu" in run.output


def test_real_coverage_report_is_stored(user, monkeypatch):
    run = make_run(user)
    patch_archive(monkeypatch)
    monkeypatch.setattr(
        "testing.services.execution.run_in_sandbox",
        lambda *args, **kwargs: sandbox_result(
            output="TOTAL 10 0 100%\n1 passed in 0.10s\n",
        ),
    )

    execute_test_run(str(run.id))

    run.refresh_from_db()
    assert run.coverage_percent is not None
    assert float(run.coverage_percent) == 100.0


def test_cleanup_and_truncation_warnings_are_stored(user, monkeypatch):
    run = make_run(user)
    patch_archive(monkeypatch)
    monkeypatch.setattr(settings, "SANDBOX_LOG_MAX_CHARS", 1000)
    monkeypatch.setattr(
        "testing.services.execution.run_in_sandbox",
        lambda *args, **kwargs: sandbox_result(
            output="1 passed in 0.10s\n" + ("x" * 5000),
            cleaned=False,
        ),
    )

    execute_test_run(str(run.id))

    run.refresh_from_db()
    assert any("tronquée" in warning for warning in run.warnings)
    assert any("supprimé automatiquement" in warning for warning in run.warnings)


def test_project_not_ready_fails_without_starting_sandbox(user, monkeypatch):
    run = make_run(user)
    set_import_status(run.project, "pending")
    monkeypatch.setattr(
        "testing.services.execution.run_in_sandbox",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not run")),
    )

    status = execute_test_run(str(run.id))

    run.refresh_from_db()
    assert status == TestRun.Status.FAILED
    assert run.error_code == "project_not_ready"


def test_completed_run_is_idempotent(user, monkeypatch):
    run = make_run(user, status=TestRun.Status.COMPLETED)
    monkeypatch.setattr(
        "testing.services.execution.run_in_sandbox",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not run")),
    )

    assert execute_test_run(str(run.id)) == TestRun.Status.COMPLETED


def test_unexpected_error_is_contained(user, monkeypatch):
    run = make_run(user)
    patch_archive(monkeypatch)
    monkeypatch.setattr(
        "testing.services.execution.run_in_sandbox",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("boom")),
    )

    status = execute_test_run(str(run.id))

    run.refresh_from_db()
    assert status == TestRun.Status.FAILED
    assert run.error_code == "test_internal_error"
    assert "boom" not in run.error
