from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from django.conf import settings
from rest_framework.test import APIClient

from analysis.tests.factories import make_run
from findings.tests.factories import make_finding
from projects.tests.factories import make_project, make_source

TOKEN = "sk-test-assistant-token-do-not-leak"
AWS_KEY = "AKIAIOSFODNN7EXAMPLE"  # pragma: allowlist secret
GITHUB_TOKEN = "ghp_" + "A" * 36


def json_reply(payload, *, status=200, headers=None):
    merged = {"Content-Type": "application/json"}
    if headers:
        merged.update(headers)
    return status, merged, json.dumps(payload).encode("utf-8")


def completion_reply(content="Réponse de test.", *, model="fake-model", status=200, headers=None):
    return json_reply(
        {
            "id": "chatcmpl-test",
            "object": "chat.completion",
            "model": model,
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
        },
        status=status,
        headers=headers,
    )


class OpenAIStub:
    def __init__(self):
        self.requests: list[dict] = []
        self.responder = lambda request: completion_reply()
        self._server = ThreadingHTTPServer(("127.0.0.1", 0), self._handler())
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self._server.server_port}/v1"

    def close(self) -> None:
        self._server.shutdown()
        self._server.server_close()
        self._thread.join(timeout=5)

    def _handler(self):
        stub = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length", "0") or 0)
                raw = self.rfile.read(min(length, 2 * 1024 * 1024))
                try:
                    body = json.loads(raw.decode("utf-8")) if raw else {}
                except (UnicodeDecodeError, ValueError):
                    body = {}
                parsed = urlsplit(self.path)
                record = {
                    "method": "POST",
                    "path": parsed.path,
                    "authorization": self.headers.get("Authorization", ""),
                    "body": body,
                    "headers": {name.lower(): value for name, value in self.headers.items()},
                }
                stub.requests.append(record)
                status, headers, payload = stub.responder(record)
                if isinstance(payload, str):
                    payload = payload.encode("utf-8")
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                try:
                    self.wfile.write(payload)
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def do_GET(self):
                self.send_response(405)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def log_message(self, format, *args):
                return

        return Handler


def slow_reply(seconds=2.0, content="Trop tard."):
    def responder(_request):
        time.sleep(seconds)
        return completion_reply(content)

    return responder


def configure_assistant(monkeypatch, *, url: str | None = None, **overrides):
    values = {
        "ASSISTANT_ENABLED": True,
        "ASSISTANT_PROVIDER": "openai_compatible",
        "ASSISTANT_BASE_URL": url or "http://127.0.0.1:9/v1",
        "ASSISTANT_MODEL": "fake-model",
        "ASSISTANT_API_KEY": TOKEN,
        "ASSISTANT_TIMEOUT_SECONDS": 5,
        "ASSISTANT_MAX_OUTPUT_TOKENS": 300,
        "ASSISTANT_MAX_QUESTION_CHARS": 2000,
        "ASSISTANT_MAX_EXCERPT_LINES": 8,
        "ASSISTANT_MAX_EXCERPT_CHARS": 1000,
        "ASSISTANT_MAX_RESPONSE_CHARS": 5000,
        "ASSISTANT_HISTORY_LIMIT": 20,
    }
    values.update(overrides)
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)


def build_project(user, *, content: str | None = None, title: str = "Injection SQL"):
    content = content or "\n".join(f"LINE-{index:02d} contenu" for index in range(1, 31))
    project = make_project(user, files=[make_source("app.py", content)])
    run = make_run(project, user, status="completed")
    finding = make_finding(
        project,
        run,
        title=title,
        evidence=f"api_key = '{AWS_KEY}'",
    )
    return project, finding


def other_client(other_user) -> APIClient:
    client = APIClient()
    client.force_authenticate(other_user)
    return client
