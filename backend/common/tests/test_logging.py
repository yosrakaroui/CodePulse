import json
import logging
import sys

from django.test import override_settings

from common.context import request_id_var
from common.logging import JsonFormatter, _known_secret_values


def _record(message: str, exc_info=None) -> logging.LogRecord:
    return logging.LogRecord(
        name="codepulse.test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg=message,
        args=(),
        exc_info=exc_info,
    )


def test_json_formatter_produces_valid_json_and_masks_secrets():
    token = request_id_var.set("req-log-1")
    try:
        output = JsonFormatter().format(_record("login password=hunter2 token=abcDEF123456"))
    finally:
        request_id_var.reset(token)

    payload = json.loads(output)
    assert payload["level"] == "INFO"
    assert payload["logger"] == "codepulse.test"
    assert payload["request_id"] == "req-log-1"
    assert payload["timestamp"].endswith("Z")
    assert "hunter2" not in payload["message"]
    assert "abcDEF123456" not in payload["message"]
    assert "***" in payload["message"]


def test_json_formatter_masks_exception_text():
    try:
        raise RuntimeError("api_key=super-secret-api-key")
    except RuntimeError:
        exc_info = sys.exc_info()

    payload = json.loads(JsonFormatter().format(_record("crash", exc_info=exc_info)))

    assert "exception" in payload
    assert "super-secret-api-key" not in payload["exception"]
    assert "RuntimeError" in payload["exception"]


@override_settings(GITHUB_TOKEN="github-token-value-long-enough")
def test_json_formatter_masks_github_token():
    _known_secret_values.cache_clear()
    try:
        payload = json.loads(
            JsonFormatter().format(_record("GitHub request token=github-token-value-long-enough"))
        )
    finally:
        _known_secret_values.cache_clear()

    assert "github-token-value-long-enough" not in payload["message"]
    assert "***" in payload["message"]


def test_json_formatter_masks_oauth_callback_query_values():
    message = (
        '"GET /api/auth/google/callback/?state=state-value&code=one-time-code '
        'HTTP/1.1" 302 0'
    )

    payload = json.loads(JsonFormatter().format(_record(message)))

    assert "state-value" not in payload["message"]
    assert "one-time-code" not in payload["message"]
    assert "state=***&code=***" in payload["message"]


def test_json_formatter_truncates_large_messages():
    payload = json.loads(JsonFormatter().format(_record("x" * 20000)))

    assert len(payload["message"]) < 9000
    assert payload["message"].endswith("[tronque]")
