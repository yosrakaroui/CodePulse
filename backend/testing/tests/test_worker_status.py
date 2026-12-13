from types import SimpleNamespace

from testing.services import worker_status
from testing.services.sandbox import SandboxStatus


def test_disabled_sandbox_does_not_query_worker(monkeypatch, settings):
    settings.SANDBOX_ENABLED = False
    monkeypatch.setattr(
        worker_status,
        "sandbox_status",
        lambda framework: SandboxStatus(framework, False, "sandbox_disabled", "image"),
    )
    monkeypatch.setattr(
        worker_status.current_app,
        "send_task",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("no task expected")),
    )

    result = worker_status.worker_sandbox_status("pytest")

    assert result.reason == "sandbox_disabled"


def test_enabled_sandbox_status_is_checked_by_worker(monkeypatch, settings):
    settings.SANDBOX_ENABLED = True
    monkeypatch.setattr(worker_status.cache, "get", lambda _key: None)
    monkeypatch.setattr(worker_status.cache, "set", lambda *args, **kwargs: None)
    captured = []

    class Result:
        def get(self, timeout):
            assert timeout == worker_status.WORKER_TIMEOUT_SECONDS
            return {
                "framework": "pytest",
                "available": True,
                "reason": "sandbox_ready",
                "image": "codepulseai/test-python:local",
            }

        def forget(self):
            captured.append("forgotten")

    def send_task(name, *, args):
        captured.append((name, args))
        return Result()

    monkeypatch.setattr(
        worker_status,
        "current_app",
        SimpleNamespace(send_task=send_task),
    )

    result = worker_status.worker_sandbox_status("pytest")

    assert result.available is True
    assert captured == [("testing.check_sandbox_status", ["pytest"]), "forgotten"]


def test_worker_timeout_is_reported_as_unavailable(monkeypatch, settings):
    settings.SANDBOX_ENABLED = True
    monkeypatch.setattr(worker_status.cache, "get", lambda _key: None)
    monkeypatch.setattr(worker_status.cache, "set", lambda *args, **kwargs: None)

    class Result:
        def get(self, timeout):
            raise TimeoutError("worker timed out")

        def forget(self):
            return None

    monkeypatch.setattr(
        worker_status,
        "current_app",
        SimpleNamespace(send_task=lambda *args, **kwargs: Result()),
    )

    result = worker_status.worker_sandbox_status("pytest")

    assert result.available is False
    assert result.reason == "worker_unavailable"
