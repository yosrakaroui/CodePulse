"""Adaptateur minimal pour une API compatible OpenAI Chat Completions.

Compatible avec Ollama (`http://host.docker.internal:11434/v1`), LM Studio ou
tout fournisseur exposant `/chat/completions`. Aucune redirection n'est suivie,
la réponse est bornée et la clé reste côté serveur.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Sequence
from http.client import HTTPException
from typing import Any

from django.conf import settings

from assistant.providers.base import (
    AIProvider,
    AIProviderError,
    ProviderCompletion,
    ProviderMessage,
)

MAX_RESPONSE_BYTES = 2 * 1024 * 1024
MAX_ERROR_BYTES = 4096


class _NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _error_code(raw: bytes) -> str:
    try:
        document: Any = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return ""
    if not isinstance(document, dict):
        return ""
    error = document.get("error")
    if not isinstance(error, dict):
        return ""
    code = error.get("code")
    return code.strip().lower() if isinstance(code, str) else ""


def _http_error_reason(status: int) -> str:
    if status in {301, 302, 303, 307, 308}:
        return "redirect_refused"
    if status == 401:
        return "unauthorized"
    if status == 403:
        return "forbidden"
    if status == 404:
        return "endpoint_not_found"
    if status == 429:
        return "rate_limited"
    if 500 <= status <= 599:
        return "provider_error"
    return "http_error"


class OpenAICompatibleProvider(AIProvider):
    name = "openai_compatible"

    def __init__(self, base_url: str, api_key: str = ""):
        self._base_url = base_url.rstrip("/")
        self._api_key = api_key

    def complete(
        self,
        *,
        model: str,
        messages: Sequence[ProviderMessage],
        timeout_seconds: int,
        max_tokens: int,
    ) -> ProviderCompletion:
        payload = {
            "model": model,
            "messages": [
                {"role": message.role, "content": message.content} for message in messages
            ],
            "temperature": 0.2,
            "max_tokens": max_tokens,
            "stream": False,
        }
        # URL validée par le service (http/https uniquement), jamais fournie par l'utilisateur.
        request = urllib.request.Request(  # noqa: S310
            f"{self._base_url}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            method="POST",
            headers={
                "Content-Type": "application/json",
                "Accept": "application/json",
                "User-Agent": f"CodePulseAI/{settings.APP_VERSION}",
            },
        )
        if self._api_key:
            request.add_header("Authorization", f"Bearer {self._api_key}")

        opener = urllib.request.build_opener(_NoRedirectHandler())
        try:
            with opener.open(request, timeout=timeout_seconds) as response:
                raw = response.read(MAX_RESPONSE_BYTES + 1)
        except urllib.error.HTTPError as exc:
            status = exc.code
            try:
                error_code = _error_code(exc.read(MAX_ERROR_BYTES))
            except (OSError, HTTPException):
                error_code = ""
            finally:
                exc.close()
            reason = _http_error_reason(status)
            if status == 404 and error_code == "model_not_found":
                reason = "model_not_found"
            raise AIProviderError(
                reason,
                "Le fournisseur d'assistant a renvoyé une erreur HTTP.",
                provider_status=status,
            ) from None
        except TimeoutError:
            raise AIProviderError(
                "timeout",
                "Le fournisseur d'assistant n'a pas répondu dans le délai imparti.",
            ) from None
        except urllib.error.URLError as exc:
            if isinstance(exc.reason, TimeoutError):
                raise AIProviderError(
                    "timeout",
                    "Le fournisseur d'assistant n'a pas répondu dans le délai imparti.",
                ) from None
            raise AIProviderError(
                "unreachable",
                "Le fournisseur d'assistant est injoignable.",
            ) from None
        except (HTTPException, OSError):
            raise AIProviderError(
                "unreachable",
                "La connexion au fournisseur d'assistant a échoué.",
            ) from None

        if len(raw) > MAX_RESPONSE_BYTES:
            raise AIProviderError(
                "response_too_large",
                "La réponse du fournisseur d'assistant dépasse la taille autorisée.",
            )
        try:
            document: Any = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            raise AIProviderError(
                "invalid_response",
                "La réponse du fournisseur d'assistant n'est pas un JSON valide.",
            ) from None

        content = _extract_content(document)
        if not content:
            raise AIProviderError(
                "invalid_response",
                "La réponse du fournisseur d'assistant ne contient aucun texte.",
            )
        response_model = document.get("model") if isinstance(document, dict) else None
        return ProviderCompletion(
            content=content,
            provider=self.name,
            model=str(response_model or model)[:120],
        )


def _extract_content(document: Any) -> str:
    if not isinstance(document, dict):
        return ""
    choices = document.get("choices")
    if not isinstance(choices, list) or not choices:
        return ""
    first = choices[0]
    if not isinstance(first, dict):
        return ""
    message = first.get("message")
    if not isinstance(message, dict):
        return ""
    content = message.get("content")
    return content.strip() if isinstance(content, str) else ""
