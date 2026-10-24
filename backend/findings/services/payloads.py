from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

SEVERITY_CHOICES = (
    ("critical", "Critique"),
    ("high", "Élevée"),
    ("medium", "Moyenne"),
    ("low", "Faible"),
    ("info", "Information"),
)
SEVERITIES = frozenset(value for value, _label in SEVERITY_CHOICES)
SEVERITY_ORDER = {value: index for index, (value, _label) in enumerate(SEVERITY_CHOICES)}

CONFIDENCE_CHOICES = (
    ("high", "Élevée"),
    ("medium", "Moyenne"),
    ("low", "Faible"),
)
CONFIDENCES = frozenset(value for value, _label in CONFIDENCE_CHOICES)

CATEGORY_CHOICES = (
    ("security", "Sécurité"),
    ("secrets", "Secrets"),
    ("quality", "Qualité"),
    ("maintainability", "Maintenabilité"),
    ("reliability", "Fiabilité"),
)
CATEGORIES = frozenset(value for value, _label in CATEGORY_CHOICES)


@dataclass(frozen=True, slots=True)
class FindingPayload:
    analyzer: str
    rule_id: str
    category: str
    severity: str
    confidence: str
    title: str
    message: str
    file_path: str
    line_start: int | None = None
    line_end: int | None = None
    column_start: int | None = None
    remediation: str = ""
    evidence: str = ""
    metadata: dict[str, Any] = field(default_factory=dict)
    sensitive: bool = False
