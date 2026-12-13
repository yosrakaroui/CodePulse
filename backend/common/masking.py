"""Masquage centralisé des secrets (logs, extraits de code, rapports)."""

from __future__ import annotations

import re

_BEARER_RE = re.compile(r"(?i)\b(Bearer|Basic)\s+[A-Za-z0-9._~+/=-]{6,}")
_AUTHORIZATION_HEADER_RE = re.compile(r"(?i)\bauthorization\b\s*[:=]\s*[^\r\n]+")
_ASSIGNMENT_RE = re.compile(
    r"(?i)\b("
    r"(?:[a-z0-9]+[_-]){0,3}(?:"
    r"password|passwd|pwd|secret|secret[_-]?key|token|api[_-]?key|access[_-]?key|"
    r"private[_-]?key|authorization|client[_-]?secret"
    r")\b)(\s*[:=]\s*)"
    r"(\"[^\"\n]*\"|'[^'\n]*'|[^\s,;}\]\n]+)"
)
_URL_CREDENTIALS_RE = re.compile(r"(?i)\b(https?://)([^/\s:@]+):([^/\s@]+)@")
_OAUTH_QUERY_SECRET_RE = re.compile(
    r"(?i)([?&](?:code|state|access_token|refresh_token|id_token|code_verifier|client_secret)=)"
    r"[^&\s\"']+"
)
_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")
_PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN (?:[A-Z0-9 ]+ )?PRIVATE KEY-----.*?-----END (?:[A-Z0-9 ]+ )?PRIVATE KEY-----",
    re.DOTALL,
)
_AWS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
_GITHUB_TOKEN_RE = re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")
_SLACK_TOKEN_RE = re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")
_REDACTED = "***"


def _mask_assignment(match: re.Match[str]) -> str:
    raw_value = match.group(3)
    quote = raw_value[0] if raw_value and raw_value[0] in {'"', "'"} else ""
    return f"{match.group(1)}{match.group(2)}{quote}{_REDACTED}{quote}"


def mask_known_values(text: str, values: list[str] | tuple[str, ...]) -> str:
    """Masque des valeurs secrètes connues (clé Django, mot de passe DB, clé IA)."""
    for value in sorted({v for v in values if v and len(v) >= 6}, key=len, reverse=True):
        text = text.replace(value, _REDACTED)
    return text


def mask_secrets(text: str | None) -> str:
    if not text:
        return ""
    masked = _PRIVATE_KEY_RE.sub("[CLE PRIVEE MASQUEE]", text)
    masked = _URL_CREDENTIALS_RE.sub(r"\1\2:***@", masked)
    masked = _OAUTH_QUERY_SECRET_RE.sub(r"\1***", masked)
    masked = _AUTHORIZATION_HEADER_RE.sub("authorization: ***", masked)
    masked = _BEARER_RE.sub(r"\1 ***", masked)
    masked = _JWT_RE.sub(_REDACTED, masked)
    masked = _AWS_KEY_RE.sub(_REDACTED, masked)
    masked = _GITHUB_TOKEN_RE.sub(_REDACTED, masked)
    masked = _SLACK_TOKEN_RE.sub(_REDACTED, masked)
    masked = _ASSIGNMENT_RE.sub(_mask_assignment, masked)
    return masked
