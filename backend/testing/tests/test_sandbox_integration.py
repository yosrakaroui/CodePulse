"""Tests réels de la sandbox Docker.

Exécution explicite :
  RUN_SANDBOX_TESTS=1 SANDBOX_ENABLED=true pytest -m sandbox \
      testing/tests/test_sandbox_integration.py

Ils sont ignorés par défaut pour que la suite unitaire ne dépende pas de Docker.
"""

import os
import time

import pytest
from django.conf import settings
from rest_framework.test import APIClient

from projects.tests.factories import make_project, make_source
from testing.models import TestRun
from testing.services.execution import execute_test_run
from testing.services.sandbox import sandbox_status
from testing.tests.factories import make_test_run
from testing.tests.helpers import no_containers_for_label

pytestmark = [pytest.mark.django_db, pytest.mark.sandbox, pytest.mark.slow]

SENTINEL = "codepulse-sandbox-sentinel-4f7a"


@pytest.fixture
def sandbox_env(monkeypatch):
    if os.environ.get("RUN_SANDBOX_TESTS") != "1":
        pytest.skip("RUN_SANDBOX_TESTS=1 requis pour les tests sandbox réels.")
    monkeypatch.setattr(settings, "SANDBOX_ENABLED", True)
    monkeypatch.setattr(settings, "SANDBOX_TIMEOUT_SECONDS", 60)


def execute(user, files, *, framework="pytest"):
    if not sandbox_status(framework).available:
        pytest.skip(f"Sandbox {framework} indisponible : {sandbox_status(framework).reason}")
    project = make_project(user, [make_source(path, content) for path, content in files])
    run = make_test_run(project, user, framework=framework)
    status = execute_test_run(str(run.id))
    run.refresh_from_db()
    assert no_containers_for_label(str(run.id)), "le conteneur sandbox doit être supprimé"
    return status, run


def test_pytest_pass_and_fail_counts(user, sandbox_env):
    status, run = execute(
        user,
        [
            (
                "test_math.py",
                "def test_ok():\n"
                "    assert 1 + 1 == 2\n\n"
                "def test_bad():\n"
                "    assert 1 + 1 == 3\n",
            )
        ],
    )

    assert status == TestRun.Status.COMPLETED, run.output
    assert (run.total, run.passed, run.failed) == (2, 1, 1)
    assert run.exit_code == 1
    assert run.error_code == "tests_failed"
    assert run.duration_ms and run.duration_ms > 0
    assert "1 failed" in run.output


def test_permissions_network_and_secret_isolation(user, sandbox_env, monkeypatch):
    monkeypatch.setenv("CODEPULSE_SANDBOX_SENTINEL", SENTINEL)
    test_source = f"""
import os
import pathlib
import socket

import pytest


EXPECTED_MEMORY = {settings.SANDBOX_MEMORY_MB}
EXPECTED_PIDS = {settings.SANDBOX_PIDS_LIMIT}
EXPECTED_CPUS = {float(settings.SANDBOX_CPUS)}


def test_sandbox_is_restricted():
    print("UID=" + str(os.geteuid()))
    print("ENVDUMP=" + "|".join(f"{{key}}={{value}}" for key, value in sorted(os.environ.items())))
    assert os.geteuid() == 1000
    with pytest.raises(OSError):
        pathlib.Path("/opt/codepulse-denied").write_text("nope")
    with pytest.raises(PermissionError):
        open("/etc/shadow", "r")
    pathlib.Path("/workspace/writable.txt").write_text("ok")
    assert not pathlib.Path("/var/run/docker.sock").exists()
    assert not pathlib.Path("/sandbox_sources").exists()
    assert not pathlib.Path("/sandbox_results").exists()
    assert "CODEPULSE_SANDBOX_SENTINEL" not in os.environ
    assert "DATABASE_URL" not in os.environ
    with pytest.raises(OSError):
        socket.create_connection(("1.1.1.1", 80), timeout=1)

    cgroup = pathlib.Path("/sys/fs/cgroup")
    memory_max = (cgroup / "memory.max").read_text().strip()
    pids_max = (cgroup / "pids.max").read_text().strip()
    cpu_max = (cgroup / "cpu.max").read_text().split()
    print(f"CGROUP memory={{memory_max}} pids={{pids_max}} cpu={{cpu_max}}")
    assert memory_max != "max"
    assert int(memory_max) <= EXPECTED_MEMORY * 1024 * 1024
    assert pids_max != "max"
    assert int(pids_max) <= EXPECTED_PIDS
    quota, period = int(cpu_max[0]), int(cpu_max[1])
    assert quota <= period * EXPECTED_CPUS + 1
"""
    status, run = execute(user, [("test_isolation.py", test_source)])

    assert status == TestRun.Status.COMPLETED, run.output
    assert run.total == 1
    assert run.failed == 0, run.output
    assert "UID=1000" in run.output
    assert "CGROUP" in run.output
    assert SENTINEL not in run.output


def test_timeout_stops_container_and_cleans_up(user, sandbox_env, monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_TIMEOUT_SECONDS", 2)
    started = time.monotonic()
    status, run = execute(
        user,
        [
            (
                "test_slow.py",
                "import time\n\ndef test_slow():\n    time.sleep(30)\n",
            )
        ],
    )
    elapsed = time.monotonic() - started

    assert status == TestRun.Status.FAILED
    assert run.timed_out is True
    assert run.error_code == "test_timeout"
    assert 1.5 <= elapsed < 30
    assert run.duration_ms is not None


def test_failing_collection_and_missing_tests_are_reported(user, sandbox_env):
    status, run = execute(user, [("app.py", "print('pas de test ici')\n")])

    assert status == TestRun.Status.FAILED
    assert run.error_code == "no_tests"


def test_missing_framework_binary_is_reported(user, sandbox_env, monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_NODE_IMAGE", settings.SANDBOX_PYTHON_IMAGE)
    status, run = execute(
        user,
        [("math.test.js", "test('ok', () => { expect(1).toBe(1); });\n")],
        framework="jest",
    )

    assert status == TestRun.Status.FAILED
    assert run.error_code == "test_framework_unavailable"


def test_jest_runs_real_tests(user, sandbox_env):
    status, run = execute(
        user,
        [
            (
                "math.test.js",
                "test('ok', () => { expect(1 + 1).toBe(2); });\n"
                "test('bad', () => { expect(1 + 1).toBe(3); });\n",
            )
        ],
        framework="jest",
    )

    assert status == TestRun.Status.COMPLETED, run.output
    assert (run.total, run.passed, run.failed) == (2, 1, 1), run.output
    assert run.exit_code == 1


def test_vitest_runs_real_tests(user, sandbox_env):
    status, run = execute(
        user,
        [("math.test.js", "test('ok', () => { expect(1 + 1).toBe(2); });\n")],
        framework="vitest",
    )

    assert status == TestRun.Status.COMPLETED, run.output
    assert run.total == 1
    assert run.passed == 1
    assert run.failed == 0


def test_coverage_is_read_from_a_real_pytest_cov_report(user, sandbox_env):
    status, run = execute(
        user,
        [
            ("pytest.ini", "[pytest]\naddopts = --cov=. --cov-report=term\n"),
            ("calc.py", "def add(a, b):\n    return a + b\n"),
            (
                "test_calc.py",
                "from calc import add\n\n\ndef test_add():\n    assert add(1, 2) == 3\n",
            ),
        ],
    )

    assert status == TestRun.Status.COMPLETED, run.output
    assert run.passed == 1
    assert run.coverage_percent is not None
    assert 0 <= float(run.coverage_percent) <= 100


def test_api_launch_runs_real_sandbox(user, sandbox_env):
    if not sandbox_status("pytest").available:
        pytest.skip("Sandbox pytest indisponible")
    project = make_project(
        user,
        [make_source("test_api.py", "def test_ok():\n    assert 1 == 1\n")],
    )
    client = APIClient()
    client.force_authenticate(user)

    response = client.post(
        f"/api/projects/{project.id}/test-runs/",
        {},
        format="json",
    )

    assert response.status_code == 202, response.content
    run_id = response.json()["id"]
    detail = client.get(f"/api/test-runs/{run_id}/")
    assert detail.status_code == 200
    body = detail.json()
    assert body["status"] == TestRun.Status.COMPLETED, body["output"]
    assert body["total"] == 1
    assert body["passed"] == 1
    assert body["failed"] == 0
    assert no_containers_for_label(run_id)
