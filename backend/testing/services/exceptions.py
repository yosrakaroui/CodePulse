from __future__ import annotations

from uuid import UUID


class TestingError(Exception):
    code = "testing_error"

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        if code:
            self.code = code


class TestRejected(TestingError):
    code = "test_run_rejected"


class UnsupportedFramework(TestRejected):
    code = "test_framework_unavailable"


class TestRunInProgress(TestRejected):
    code = "test_run_in_progress"

    def __init__(self, run_id: UUID) -> None:
        super().__init__("Une exécution de tests est déjà en cours pour ce projet.")
        self.run_id = run_id


class SandboxUnavailable(TestingError):
    code = "sandbox_unavailable"


class SourcePackagingError(TestRejected):
    code = "source_packaging_failed"
