from __future__ import annotations

import os
import re
import tempfile
from collections.abc import Sequence
from contextlib import suppress
from pathlib import PurePosixPath

from detect_secrets.core import scan
from detect_secrets.settings import default_settings
from django.conf import settings

from analysis.services.analyzers.base import (
    AnalyzerOutput,
    FindingCollector,
    bounded_text,
    make_warning,
)
from findings.services.payloads import FindingPayload
from projects.services.sources import ProjectSource

_RULE_SANITIZER = re.compile(r"[^A-Z0-9]+")


def _rule_id(secret_type: str) -> str:
    normalized = _RULE_SANITIZER.sub("-", secret_type.upper()).strip("-")
    return f"SECRET-{normalized or 'INCONNU'}"[:64]


class SecretsAnalyzer:
    name = "detect_secrets"
    languages = None

    def analyze(self, files: Sequence[ProjectSource], *, max_findings: int) -> AnalyzerOutput:
        collector = FindingCollector(
            analyzer=self.name,
            max_findings=max_findings,
            per_file_max=settings.ANALYSIS_MAX_FINDINGS_PER_FILE,
        )
        warnings: list[dict] = []
        scanned_paths: list[str] = []

        with tempfile.TemporaryDirectory(prefix="codepulse-secrets-") as workdir:
            with default_settings():
                for source in files:
                    if collector.full:
                        collector.truncated = True
                        break
                    scanned_paths.append(source.path)
                    self._scan_source(source, workdir, collector, warnings)

        return AnalyzerOutput(
            findings=collector.findings,
            warnings=warnings,
            scanned_paths=scanned_paths,
            truncated=collector.truncated,
        )

    def _scan_source(
        self,
        source: ProjectSource,
        workdir: str,
        collector: FindingCollector,
        warnings: list[dict],
    ) -> None:
        suffix = PurePosixPath(source.path).suffix[:16]
        temp_path = ""
        try:
            with tempfile.NamedTemporaryFile(
                mode="wb", suffix=suffix, dir=workdir, delete=False
            ) as handle:
                temp_path = handle.name
                handle.write(source.content.encode("utf-8", errors="replace"))
            detected = list(scan.scan_file(temp_path))
        except (OSError, UnicodeError, ValueError):
            warnings.append(
                make_warning(
                    self.name,
                    "secret_scan_failed",
                    "Le fichier n'a pas pu être analysé par le détecteur de secrets.",
                    file_path=source.path,
                )
            )
            return
        finally:
            if temp_path:
                with suppress(OSError):
                    os.unlink(temp_path)

        # Une même valeur peut être signalée par plusieurs plugins. On conserve
        # le type le plus spécifique pour une même ligne et une même empreinte.
        by_location: dict[tuple[int, str], object] = {}
        for secret in detected:
            line = secret.line_number if isinstance(secret.line_number, int) else 0
            line = line if line > 0 else 1
            key = (line, getattr(secret, "secret_hash", "") or secret.type)
            previous = by_location.get(key)
            if previous is None or (
                previous.type == "Secret Keyword" and secret.type != "Secret Keyword"
            ):
                by_location[key] = secret

        for (line, _key), secret in sorted(by_location.items(), key=lambda item: item[0][0]):
            if collector.full:
                collector.truncated = True
                break
            collector.add(
                FindingPayload(
                    analyzer=self.name,
                    rule_id=_rule_id(secret.type),
                    category="secrets",
                    severity="high",
                    confidence="medium",
                    title=bounded_text(f"Secret potentiel : {secret.type}", 200),
                    message=bounded_text(
                        "Une valeur ressemblant à un secret a été détectée. "
                        "Le contenu exact n'est jamais conservé. Vérifier s'il s'agit "
                        "d'une vraie clé et la retirer du dépôt.",
                        1000,
                    ),
                    remediation=(
                        "Révoquer la valeur si elle est réelle, la retirer du dépôt et "
                        "utiliser une variable d'environnement ou un gestionnaire de secrets."
                    ),
                    file_path=source.path,
                    line_start=line,
                    evidence="",
                    metadata={
                        "secret_type": bounded_text(secret.type, 100),
                        "verified": bool(getattr(secret, "is_verified", False)),
                    },
                    sensitive=True,
                )
            )
