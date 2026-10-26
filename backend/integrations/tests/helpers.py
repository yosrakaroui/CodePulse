from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from django.conf import settings

TOKEN = "glpat_test_token_do_not_leak"


def json_reply(payload, *, status=200, headers=None):
    merged = {"Content-Type": "application/json"}
    if headers:
        merged.update(headers)
    return status, merged, json.dumps(payload).encode("utf-8")


class GitLabStub:
    def __init__(self):
        self.requests: list[dict] = []
        self.responder = lambda request: json_reply({"message": "404 Not Found"}, status=404)
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_port}"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)

    def _handler(self):
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                parsed = urlsplit(self.path)
                record = {
                    "method": "GET",
                    "path": parsed.path,
                    "query": {name: values[0] for name, values in parse_qs(parsed.query).items()},
                    "token": self.headers.get("PRIVATE-TOKEN", ""),
                    "headers": {name.lower(): value for name, value in self.headers.items()},
                }
                stub.requests.append(record)
                status, headers, body = stub.responder(record)
                if isinstance(body, str):
                    body = body.encode("utf-8")
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                try:
                    self.wfile.write(body)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, format, *args):
                return

        return Handler


def configure_gitlab(monkeypatch, *, url: str | None = None, **overrides):
    values = {
        "GITLAB_ENABLED": True,
        "GITLAB_URL": url or "https://gitlab.com",
        "GITLAB_TOKEN": TOKEN,
        "GITLAB_ALLOWED_HOSTS": ["127.0.0.1", "gitlab.com"],
        "GITLAB_TIMEOUT_SECONDS": 5,
        "GITLAB_VERIFY_TLS": True,
        "GITLAB_ALLOW_INSECURE_HTTP": True,
        "GITLAB_CACHE_SECONDS": 30,
        "GITLAB_MAX_PAGES": 5,
        "GITLAB_PAGE_SIZE": 20,
        "GITLAB_ENRICH_LIMIT": 10,
    }
    values.update(overrides)
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)


def pipeline_item(
    pipeline_id: int = 101,
    *,
    status: str = "success",
    ref: str = "main",
    sha: str = "a" * 40,
    short_id: str = "aaaaaaa",
    created_at: str = "2026-10-20T10:00:00Z",
    updated_at: str = "2026-10-20T10:05:00Z",
) -> dict:
    return {
        "id": pipeline_id,
        "iid": pipeline_id - 100,
        "status": status,
        "ref": ref,
        "sha": sha,
        "short_id": short_id,
        "source": "push",
        "created_at": created_at,
        "updated_at": updated_at,
        "web_url": "https://evil.example.invalid/ignored",
    }


def job_item(
    job_id: int,
    *,
    name: str = "rspec",
    stage: str = "test",
    status: str = "success",
    duration: float = 12.5,
) -> dict:
    return {
        "id": job_id,
        "name": name,
        "stage": stage,
        "status": status,
        "duration": duration,
        "allow_failure": False,
        "created_at": "2026-10-20T10:00:00Z",
        "started_at": "2026-10-20T10:00:05Z",
        "finished_at": "2026-10-20T10:00:20Z",
        "web_url": "https://evil.example.invalid/ignored",
    }


def deployment_item(
    deployment_id: int,
    *,
    environment: str = "production",
    status: str = "success",
    deployable: dict | None = None,
) -> dict:
    return {
        "id": deployment_id,
        "iid": deployment_id,
        "status": status,
        "ref": "main",
        "sha": "b" * 40,
        "environment": {"id": 7, "name": environment},
        "deployable": (
            deployable
            if deployable is not None
            else {"id": 900 + deployment_id, "name": "deploy", "type": "Job"}
        ),
        "created_at": "2026-10-21T08:00:00Z",
        "updated_at": "2026-10-21T08:02:00Z",
        "finished_at": "2026-10-21T08:02:00Z",
    }
