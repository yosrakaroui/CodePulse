from __future__ import annotations

import uuid

from findings.models import Finding


def make_finding(
    project,
    run,
    *,
    analyzer: str = "python_ast",
    rule_id: str = "SEC-1",
    category: str = "security",
    severity: str = "high",
    confidence: str = "high",
    title: str = "Injection SQL",
    message: str = "Requête SQL construite par concaténation.",
    remediation: str = "Utiliser des paramètres de requête.",
    file_path: str = "app.py",
    line_start: int | None = 5,
    line_end: int | None = 5,
    evidence: str = "",
    fingerprint: str | None = None,
) -> Finding:
    return Finding.objects.create(
        project=project,
        analysis_run=run,
        analyzer=analyzer,
        rule_id=rule_id,
        category=category,
        severity=severity,
        confidence=confidence,
        title=title,
        message=message,
        remediation=remediation,
        file_path=file_path,
        line_start=line_start,
        line_end=line_end,
        evidence=evidence,
        fingerprint=fingerprint or uuid.uuid4().hex,
    )
