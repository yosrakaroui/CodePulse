from __future__ import annotations

import os
import re
import shutil
import signal
import subprocess
import time
from dataclasses import dataclass

from django.conf import settings

from testing.services.exceptions import SandboxUnavailable
from testing.services.frameworks import FrameworkSpec, spec_for
from testing.services.packaging import SourceArchive

CONTAINER_PREFIX = "codepulse-test-"
RUN_LABEL = "codepulse.test_run"
DOCKER_TIMEOUT_SECONDS = 10
WORKSPACE_TMPFS_BYTES = 64 * 1024 * 1024
TMP_TMPFS_BYTES = 128 * 1024 * 1024
TMPFS_UID_GID = "uid=1000,gid=1000"


@dataclass(frozen=True, slots=True)
class SandboxStatus:
    framework: str
    available: bool
    reason: str
    image: str


@dataclass(frozen=True, slots=True)
class SandboxResult:
    exit_code: int | None
    timed_out: bool
    output: str
    stderr: str
    duration_ms: int
    cleaned: bool
    container_name: str
    docker_error: bool


def _docker_binary() -> str | None:
    return shutil.which("docker")


def sandbox_status(framework: str) -> SandboxStatus:
    spec = spec_for(framework)
    image = spec.image
    if not settings.SANDBOX_ENABLED:
        return SandboxStatus(framework, False, "sandbox_disabled", image)
    docker = _docker_binary()
    if docker is None:
        return SandboxStatus(framework, False, "docker_unavailable", image)
    try:
        probe = subprocess.run(
            [docker, "image", "inspect", "--format", "{{.Id}}", image],
            capture_output=True,
            timeout=DOCKER_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return SandboxStatus(framework, False, "docker_unavailable", image)
    if probe.returncode != 0:
        return SandboxStatus(framework, False, "image_missing", image)
    return SandboxStatus(framework, True, "sandbox_ready", image)


def require_sandbox(framework: str) -> SandboxStatus:
    status = sandbox_status(framework)
    if not status.available:
        raise SandboxUnavailable(
            "La sandbox de tests n'est pas disponible.",
            code="sandbox_unavailable",
        )
    return status


def _clamped_int(value: int, *, minimum: int, maximum: int, fallback: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError):
        return fallback
    return max(minimum, min(maximum, parsed))


def _cpus() -> str:
    try:
        value = float(settings.SANDBOX_CPUS)
    except (TypeError, ValueError):
        return "1"
    value = max(0.1, min(8.0, value))
    return f"{value:g}"


def _container_name(run_id: str) -> str:
    safe = re.sub(r"[^A-Za-z0-9_.-]", "", str(run_id))[:48]
    return f"{CONTAINER_PREFIX}{safe or 'run'}"


def _timeout_seconds(value: int | None) -> int:
    raw = settings.SANDBOX_TIMEOUT_SECONDS if value is None else value
    return _clamped_int(raw, minimum=1, maximum=900, fallback=180)


def _output_bytes() -> int:
    return max(
        1000,
        min(
            settings.SANDBOX_RESULTS_MAX_BYTES,
            settings.SANDBOX_LOG_MAX_CHARS * 4,
        ),
    )


def docker_command(spec: FrameworkSpec, *, run_id: str) -> list[str]:
    docker = _docker_binary() or "docker"
    memory_mb = _clamped_int(
        settings.SANDBOX_MEMORY_MB,
        minimum=64,
        maximum=8192,
        fallback=512,
    )
    pids_limit = _clamped_int(
        settings.SANDBOX_PIDS_LIMIT,
        minimum=16,
        maximum=4096,
        fallback=256,
    )
    name = _container_name(run_id)
    return [
        docker,
        "run",
        "-i",
        "--rm",
        "--name",
        name,
        "--label",
        f"{RUN_LABEL}={run_id}",
        "--network",
        "none",
        "--read-only",
        "--user",
        "1000:1000",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--pids-limit",
        str(pids_limit),
        "--memory",
        f"{memory_mb}m",
        "--memory-swap",
        f"{memory_mb}m",
        "--cpus",
        _cpus(),
        "--stop-timeout",
        "1",
        "--hostname",
        "codepulse-sandbox",
        "--tmpfs",
        f"/workspace:rw,nosuid,size={WORKSPACE_TMPFS_BYTES},{TMPFS_UID_GID}",
        "--tmpfs",
        f"/tmp:rw,noexec,nosuid,size={TMP_TMPFS_BYTES},{TMPFS_UID_GID}",
        "--env",
        f"CODEPULSE_OUTPUT_BYTES={_output_bytes()}",
        "--workdir",
        "/workspace",
        spec.image,
        *spec.command,
    ]


def _terminate(proc: subprocess.Popen) -> None:
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except (OSError, ProcessLookupError):
        try:
            proc.kill()
        except OSError:
            pass


def _cleanup_container(name: str) -> bool:
    docker = _docker_binary()
    if docker is None:
        return False
    try:
        result = subprocess.run(
            [docker, "rm", "-f", name],
            capture_output=True,
            timeout=15,
            check=False,
            text=True,
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    if result.returncode == 0:
        return True
    message = f"{result.stdout}\n{result.stderr}".lower()
    return "no such container" in message or "already in progress" in message


def _docker_error(stderr: str) -> bool:
    lowered = stderr.lower()
    return "error response from daemon" in lowered or "cannot connect to the docker daemon" in (
        lowered
    )


def run_in_sandbox(
    framework: str,
    archive: SourceArchive,
    *,
    run_id: str,
    timeout_seconds: int | None = None,
) -> SandboxResult:
    spec = spec_for(framework)
    require_sandbox(framework)

    timeout = _timeout_seconds(timeout_seconds)
    name = _container_name(run_id)
    command = docker_command(spec, run_id=run_id)
    started = time.monotonic()
    timed_out = False
    stdout = b""
    stderr = b""
    try:
        proc = subprocess.Popen(
            command,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
    except OSError as exc:
        raise SandboxUnavailable(
            "Impossible de démarrer le conteneur de test.",
            code="sandbox_unavailable",
        ) from exc

    try:
        try:
            stdout, stderr = proc.communicate(input=archive.data, timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            _terminate(proc)
            stdout, stderr = proc.communicate()
    finally:
        cleaned = _cleanup_container(name)

    duration_ms = int((time.monotonic() - started) * 1000)
    stderr_text = stderr.decode("utf-8", errors="replace")
    return SandboxResult(
        exit_code=None if timed_out else proc.returncode,
        timed_out=timed_out,
        output=stdout.decode("utf-8", errors="replace"),
        stderr=stderr_text,
        duration_ms=duration_ms,
        cleaned=cleaned,
        container_name=name,
        docker_error=_docker_error(stderr_text),
    )
