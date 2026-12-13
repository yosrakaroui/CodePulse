from __future__ import annotations

import subprocess

from django.conf import settings

from testing.services.packaging import SourceArchive
from testing.services.sandbox import SandboxResult, SandboxStatus

DUMMY_ARCHIVE = SourceArchive(
    data=b"fake-tar",
    files=1,
    bytes_count=8,
    sensitive_excluded=0,
    vcs_excluded=0,
)


class NoopTask:
    @staticmethod
    def delay(run_id):
        return None


class FailingTask:
    @staticmethod
    def delay(run_id):
        raise RuntimeError("broker unavailable")


def allow_sandbox(monkeypatch, *, available: bool = True, reason: str = "sandbox_ready"):
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", True)
    monkeypatch.setattr(
        "testing.services.execution.worker_sandbox_status",
        lambda framework: SandboxStatus(framework, available, reason, "image:test"),
    )


def sandbox_result(
    *,
    exit_code: int | None = 0,
    timed_out: bool = False,
    output: str = "",
    stderr: str = "",
    cleaned: bool = True,
    docker_error: bool = False,
) -> SandboxResult:
    return SandboxResult(
        exit_code=exit_code,
        timed_out=timed_out,
        output=output,
        stderr=stderr,
        duration_ms=123,
        cleaned=cleaned,
        container_name="codepulse-test-fake",
        docker_error=docker_error,
    )


def no_containers_for_label(run_id: str) -> bool:
    result = subprocess.run(
        [
            "docker",
            "ps",
            "-a",
            "--filter",
            f"label=codepulse.test_run={run_id}",
            "--format",
            "{{.ID}}",
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    return not result.stdout.strip()
