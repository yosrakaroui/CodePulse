from __future__ import annotations

import hashlib
from collections.abc import Iterable, Sequence
from typing import Any

from common.masking import mask_secrets
from findings.models import Finding
from findings.services.payloads import (
    CATEGORIES,
    CONFIDENCES,
    SEVERITIES,
    SEVERITY_CHOICES,
    FindingPayload,
)

SENSITIVE_EVIDENCE = "[valeur masquée — contenu non conservé]"


def _bounded(value: object, limit: int, *, mask: bool = True) -> str:
    text = "" if value is None else str(value)
    if mask:
        text = mask_secrets(text)
    return text.replace("\x00", " ").strip()[:limit]


def _positive_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if value > 0 else None


def _clean_json(value: Any, depth: int = 0) -> Any:
    if depth > 3:
        return None
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value
    if isinstance(value, str):
        return mask_secrets(value)[:200]
    if isinstance(value, (list, tuple)):
        return [_clean_json(item, depth + 1) for item in list(value)[:20]]
    if isinstance(value, dict):
        return {
            str(key)[:64]: _clean_json(item, depth + 1) for key, item in list(value.items())[:20]
        }
    return mask_secrets(str(value))[:200]


def _fingerprint(payload: FindingPayload, file_path: str) -> str:
    raw = "|".join(
        [
            payload.analyzer,
            payload.rule_id,
            file_path,
            str(_positive_int(payload.line_start) or 0),
        ]
    )
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _normalize(payload: FindingPayload, evidence_max_chars: int) -> Finding:
    file_path = _bounded(payload.file_path, 1024, mask=False)
    if not file_path:
        raise ValueError("Un finding doit référencer un fichier.")

    severity = payload.severity if payload.severity in SEVERITIES else "info"
    confidence = payload.confidence if payload.confidence in CONFIDENCES else "low"
    category = payload.category if payload.category in CATEGORIES else "quality"

    if payload.sensitive:
        evidence = SENSITIVE_EVIDENCE
        metadata = {}
    else:
        evidence = _bounded(payload.evidence, evidence_max_chars)
        metadata = _clean_json(payload.metadata)
    if not isinstance(metadata, dict):
        metadata = {}

    line_start = _positive_int(payload.line_start)
    line_end = _positive_int(payload.line_end)
    if line_end is not None and line_start is not None and line_end < line_start:
        line_end = line_start

    return Finding(
        analyzer=_bounded(payload.analyzer, 32, mask=False),
        rule_id=_bounded(payload.rule_id, 64, mask=False),
        category=category,
        severity=severity,
        confidence=confidence,
        title=_bounded(payload.title, 200) or _bounded(payload.rule_id, 200),
        message=_bounded(payload.message, 1000) or _bounded(payload.title, 1000),
        remediation=_bounded(payload.remediation, 1000),
        file_path=file_path,
        line_start=line_start,
        line_end=line_end,
        column_start=_positive_int(payload.column_start),
        evidence=evidence,
        fingerprint=_fingerprint(payload, file_path),
        metadata=metadata,
    )


def build_finding_rows(
    *,
    analysis_run_id,
    project_id,
    payloads: Sequence[FindingPayload],
    evidence_max_chars: int = 300,
) -> tuple[list[Finding], dict[str, int]]:
    rows: list[Finding] = []
    seen: set[str] = set()
    counts = {value: 0 for value, _label in SEVERITY_CHOICES}

    for payload in payloads:
        finding = _normalize(payload, evidence_max_chars)
        if finding.fingerprint in seen:
            continue
        seen.add(finding.fingerprint)
        finding.analysis_run_id = analysis_run_id
        finding.project_id = project_id
        rows.append(finding)
        counts[finding.severity] += 1

    return rows, counts


def store_findings(
    *,
    analysis_run_id,
    project_id,
    payloads: Iterable[FindingPayload],
    evidence_max_chars: int = 300,
) -> tuple[int, dict[str, int]]:
    rows, counts = build_finding_rows(
        analysis_run_id=analysis_run_id,
        project_id=project_id,
        payloads=list(payloads),
        evidence_max_chars=evidence_max_chars,
    )
    if rows:
        Finding.objects.bulk_create(rows, batch_size=200)
    return len(rows), counts
