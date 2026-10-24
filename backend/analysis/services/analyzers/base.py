from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Protocol

from common.masking import mask_secrets
from findings.services.payloads import FindingPayload
from projects.services.sources import ProjectSource

MAX_WARNING_MESSAGE = 300


@dataclass
class AnalyzerOutput:
    findings: list[FindingPayload] = field(default_factory=list)
    warnings: list[dict] = field(default_factory=list)
    scanned_paths: list[str] = field(default_factory=list)
    truncated: bool = False

    @property
    def files_scanned(self) -> int:
        return len(self.scanned_paths)


@dataclass
class FindingCollector:
    analyzer: str
    max_findings: int
    per_file_max: int
    findings: list[FindingPayload] = field(default_factory=list)
    truncated: bool = field(default=False)
    _per_file: dict[str, int] = field(default_factory=dict)

    @property
    def full(self) -> bool:
        return len(self.findings) >= self.max_findings

    def add(self, payload: FindingPayload) -> bool:
        if self.full:
            self.truncated = True
            return False
        count = self._per_file.get(payload.file_path, 0)
        if count >= self.per_file_max:
            self.truncated = True
            return False
        self.findings.append(payload)
        self._per_file[payload.file_path] = count + 1
        return True


class Analyzer(Protocol):
    name: str
    languages: frozenset[str] | None

    def analyze(self, files: Sequence[ProjectSource], *, max_findings: int) -> AnalyzerOutput: ...


def make_warning(
    analyzer: str,
    code: str,
    message: str,
    *,
    file_path: str = "",
    line: int | None = None,
) -> dict:
    warning = {
        "analyzer": analyzer,
        "code": code,
        "message": mask_secrets(message)[:MAX_WARNING_MESSAGE],
    }
    if file_path:
        warning["file_path"] = file_path[:1024]
    if isinstance(line, int) and line > 0:
        warning["line"] = line
    return warning


def evidence_from_line(lines: Sequence[str], line_number: int | None, max_chars: int) -> str:
    if not line_number or line_number < 1 or line_number > len(lines):
        return ""
    return mask_secrets(lines[line_number - 1]).strip()[:max_chars]


def bounded_text(value: object, limit: int) -> str:
    return mask_secrets("" if value is None else str(value)).strip()[:limit]
