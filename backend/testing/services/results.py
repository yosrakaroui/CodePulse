from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation

from django.conf import settings

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")
PRIVATE_KEY_RE = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----",
    re.DOTALL,
)
URL_CREDENTIALS_RE = re.compile(
    r"(?i)([a-z][a-z0-9+.-]*://)([^/\s:@]+):([^@\s/]+)@",
)
BEARER_RE = re.compile(r"(?i)\b(bearer)\s+[A-Za-z0-9._~+/=-]{8,}")
JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\.[A-Za-z0-9_-]{5,}\b")
AWS_KEY_RE = re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b")
OPENAI_KEY_RE = re.compile(r"\bsk-[A-Za-z0-9_-]{16,}\b")
ASSIGNMENT_RE = re.compile(
    r"(?im)\b(password|passwd|pwd|secret|token|api[_-]?key|access[_-]?key|authorization)"
    r"\b(\s*[:=]\s*)([^\s,;]{4,})"
)
PYTEST_SUMMARY_RE = re.compile(
    r"(\d+)\s+(passed|failed|skipped|error|errors|xfailed|xpassed|deselected)\b"
)
JEST_SUMMARY_RE = re.compile(r"(\d+)\s+(failed|passed|skipped|todo|pending|total)\b")
VITEST_SEGMENT_RE = re.compile(r"(\d+)\s+(failed|passed|skipped|todo)\b")
COVERAGE_PYTEST_RE = re.compile(r"(?m)^TOTAL\b.*?(\d+(?:\.\d+)?)%\s*$")
COVERAGE_JS_RE = re.compile(r"(?m)^All files\s*\|\s*(\d+(?:\.\d+)?)\s*\|")
COVERAGE_ALT_RE = re.compile(r"(?im)^\s*All files\s*\|.*?(\d+(?:\.\d+)?)\s*\|?\s*$")
INFRA_CODES = {
    "test_timeout",
    "no_tests",
    "test_framework_unavailable",
    "sandbox_setup_failed",
    "sandbox_oom",
    "test_command_failed",
}


@dataclass(frozen=True, slots=True)
class ParsedResults:
    total: int = 0
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0
    coverage_percent: Decimal | None = None
    error_code: str = ""
    error_message: str = ""
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def has_failures(self) -> bool:
        return self.failed > 0 or self.errors > 0


@dataclass(slots=True)
class _Counts:
    total: int | None = None
    passed: int = 0
    failed: int = 0
    skipped: int = 0
    errors: int = 0

    def resolved_total(self) -> int:
        counted = self.passed + self.failed + self.skipped
        if self.total is not None:
            return max(self.total, counted)
        return counted


def _pytest_counts(text: str) -> _Counts:
    counts = _Counts()
    summary_lines = [line for line in text.splitlines() if " in " in line]
    summary = summary_lines[-1] if summary_lines else ""
    if "no tests ran" in text.lower() and not PYTEST_SUMMARY_RE.search(summary):
        return counts
    for value, label in PYTEST_SUMMARY_RE.findall(summary):
        amount = int(value)
        if label == "passed":
            counts.passed += amount
        elif label == "failed":
            counts.failed += amount
        elif label in ("error", "errors"):
            counts.errors += amount
        elif label in ("skipped", "xfailed"):
            counts.skipped += amount
        elif label == "xpassed":
            counts.passed += amount
    if "no tests ran" in text.lower():
        counts.total = 0
    return counts


def _jest_counts(text: str) -> _Counts:
    counts = _Counts()
    for line in text.splitlines():
        if not line.strip().startswith("Tests:"):
            continue
        for value, label in JEST_SUMMARY_RE.findall(line):
            amount = int(value)
            if label == "passed":
                counts.passed += amount
            elif label == "failed":
                counts.failed += amount
            elif label in ("skipped", "todo", "pending"):
                counts.skipped += amount
            elif label == "total":
                counts.total = amount
        break
    return counts


def _vitest_counts(text: str) -> _Counts:
    counts = _Counts()
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped.startswith("Tests"):
            continue
        match = re.search(r"\((\d+)\)\s*$", stripped)
        if match:
            counts.total = int(match.group(1))
        for value, label in VITEST_SEGMENT_RE.findall(stripped):
            amount = int(value)
            if label == "passed":
                counts.passed += amount
            elif label == "failed":
                counts.failed += amount
            elif label in ("skipped", "todo"):
                counts.skipped += amount
        break
    errors_match = re.search(r"(?m)^\s*Errors\s+(\d+)\s+error", text)
    if errors_match:
        counts.errors = int(errors_match.group(1))
    return counts


def _coverage(framework: str, text: str) -> Decimal | None:
    match = None
    if framework == "pytest":
        match = COVERAGE_PYTEST_RE.search(text)
    else:
        match = COVERAGE_JS_RE.search(text) or COVERAGE_ALT_RE.search(text)
    if not match:
        return None
    try:
        value = Decimal(match.group(1))
    except InvalidOperation:
        return None
    if value < 0 or value > 100:
        return None
    return value.quantize(Decimal("0.01"))


def _not_found(text: str, framework: str) -> bool:
    lowered = text.lower()
    if framework == "pytest":
        return "no module named pytest" in lowered or "pytest: not found" in lowered
    return f"{framework}: not found" in lowered


def parse_test_results(
    framework: str,
    *,
    output: str,
    exit_code: int | None,
    timed_out: bool,
) -> ParsedResults:
    warnings: list[str] = []
    if timed_out:
        return ParsedResults(
            error_code="test_timeout",
            error_message="L'exécution des tests a dépassé le délai maximal.",
            warnings=("Les résultats partiels peuvent être incomplets.",),
        )

    lowered = output.lower()
    if "[codepulse:workspace-error]" in lowered:
        return ParsedResults(
            error_code="sandbox_setup_failed",
            error_message="La préparation de l'espace de travail sandbox a échoué.",
        )
    if exit_code == 137:
        return ParsedResults(
            error_code="sandbox_oom",
            error_message="La sandbox a été arrêtée, probablement par manque de mémoire.",
        )
    if _not_found(output, framework):
        return ParsedResults(
            error_code="test_framework_unavailable",
            error_message=f"Le framework {framework} n'est pas disponible dans la sandbox.",
        )
    if framework != "pytest" and "no tests found" in lowered:
        return ParsedResults(
            error_code="no_tests",
            error_message="Aucun test n'a été collecté par le framework.",
        )
    if framework == "pytest" and "no tests ran" in lowered:
        return ParsedResults(
            error_code="no_tests",
            error_message="Aucun test n'a été collecté par pytest.",
        )

    if framework == "pytest":
        counts = _pytest_counts(output)
    elif framework == "jest":
        counts = _jest_counts(output)
    elif framework == "vitest":
        counts = _vitest_counts(output)
    else:
        return ParsedResults(
            error_code="test_framework_unavailable",
            error_message="Framework de test non pris en charge.",
        )

    total = counts.resolved_total()
    coverage = _coverage(framework, output)

    if total == 0:
        return ParsedResults(
            coverage_percent=coverage,
            error_code="no_tests",
            error_message="Aucun test n'a été collecté.",
            warnings=tuple(warnings),
        )

    if counts.failed or counts.errors:
        return ParsedResults(
            total=total,
            passed=counts.passed,
            failed=counts.failed,
            skipped=counts.skipped,
            errors=counts.errors,
            coverage_percent=coverage,
            error_code="tests_failed",
            error_message=f"{counts.failed + counts.errors} test(s) en échec ou en erreur.",
            warnings=tuple(warnings),
        )

    if exit_code not in (0, None):
        return ParsedResults(
            total=total,
            passed=counts.passed,
            failed=counts.failed,
            skipped=counts.skipped,
            errors=counts.errors,
            coverage_percent=coverage,
            error_code="test_command_failed",
            error_message=f"La commande de test s'est terminée avec le code {exit_code}.",
            warnings=tuple(warnings),
        )

    return ParsedResults(
        total=total,
        passed=counts.passed,
        failed=counts.failed,
        skipped=counts.skipped,
        errors=counts.errors,
        coverage_percent=coverage,
        warnings=tuple(warnings),
    )


def _secret_values() -> list[str]:
    values: set[str] = set()
    secret_suffixes = ("_PASSWORD", "_SECRET", "_TOKEN", "_API_KEY", "_KEY")
    for name in dir(settings):
        if name.startswith("_") or not name.endswith(secret_suffixes):
            continue
        value = getattr(settings, name, "")
        if isinstance(value, str) and len(value) >= 8:
            values.add(value)
    database = getattr(settings, "DATABASES", {}).get("default", {})
    password = database.get("PASSWORD")
    if isinstance(password, str) and len(password) >= 8:
        values.add(password)
    return sorted(values, key=len, reverse=True)


def sanitize_output(text: str) -> tuple[str, bool]:
    if not text:
        return "", False
    cleaned = ANSI_RE.sub("", text)
    cleaned = PRIVATE_KEY_RE.sub("<secret-privé-masqué>", cleaned)
    cleaned = URL_CREDENTIALS_RE.sub(r"\1<identifiants-masqués>@", cleaned)
    cleaned = BEARER_RE.sub(r"\1 <jeton-masqué>", cleaned)
    cleaned = JWT_RE.sub("<jeton-jwt-masqué>", cleaned)
    cleaned = AWS_KEY_RE.sub("<clé-aws-masquée>", cleaned)
    cleaned = OPENAI_KEY_RE.sub("<clé-api-masquée>", cleaned)
    cleaned = ASSIGNMENT_RE.sub(r"\1\2<valeur-masquée>", cleaned)
    for secret in _secret_values():
        cleaned = cleaned.replace(secret, "<secret-masqué>")

    limit = max(1000, settings.SANDBOX_LOG_MAX_CHARS)
    truncated = len(cleaned) > limit
    if truncated:
        cleaned = cleaned[:limit] + "\n[codepulse:sortie-tronquée]"
    return cleaned, truncated
