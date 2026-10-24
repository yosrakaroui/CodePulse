from __future__ import annotations

from collections.abc import Sequence

from django.conf import settings
from radon.complexity import cc_rank, cc_visit
from radon.metrics import mi_visit
from radon.visitors import Function

from analysis.services.analyzers.base import (
    AnalyzerOutput,
    FindingCollector,
    bounded_text,
    evidence_from_line,
    make_warning,
)
from findings.services.payloads import FindingPayload
from projects.services.sources import ProjectSource


class RadonAnalyzer:
    name = "radon"
    languages = frozenset({"python"})

    def analyze(self, files: Sequence[ProjectSource], *, max_findings: int) -> AnalyzerOutput:
        collector = FindingCollector(
            analyzer=self.name,
            max_findings=max_findings,
            per_file_max=settings.ANALYSIS_MAX_FINDINGS_PER_FILE,
        )
        warnings: list[dict] = []
        scanned_paths: list[str] = []
        evidence_limit = settings.ANALYSIS_EVIDENCE_MAX_CHARS
        complexity_threshold = settings.ANALYSIS_COMPLEXITY_THRESHOLD
        maintainability_threshold = settings.ANALYSIS_MAINTAINABILITY_THRESHOLD

        for source in files:
            if collector.full:
                collector.truncated = True
                break
            scanned_paths.append(source.path)
            lines = source.content.splitlines()
            try:
                blocks = cc_visit(source.content)
            except (SyntaxError, ValueError, RecursionError) as exc:
                warnings.append(
                    make_warning(
                        self.name,
                        "radon_syntax_error",
                        "Le fichier Python n'a pas pu être mesuré : syntaxe invalide "
                        "ou trop complexe.",
                        file_path=source.path,
                        line=getattr(exc, "lineno", None),
                    )
                )
                continue

            functions = [block for block in blocks if isinstance(block, Function)]
            functions.sort(key=lambda block: block.complexity, reverse=True)
            for block in functions:
                if collector.full:
                    collector.truncated = True
                    break
                if block.complexity <= complexity_threshold:
                    continue
                rank = cc_rank(block.complexity)
                severity = "high" if block.complexity > 30 else "medium"
                line = block.lineno
                collector.add(
                    FindingPayload(
                        analyzer=self.name,
                        rule_id="RADON-COMPLEXITY",
                        category="maintainability",
                        severity=severity,
                        confidence="high",
                        title="Complexité cyclomatique élevée",
                        message=bounded_text(
                            f"La fonction {block.name} a une complexité cyclomatique de "
                            f"{block.complexity} (rang {rank}, seuil {complexity_threshold}).",
                            1000,
                        ),
                        remediation=bounded_text(
                            "Découper la fonction en unités plus petites et réduire les branches.",
                            1000,
                        ),
                        file_path=source.path,
                        line_start=line,
                        line_end=block.endline,
                        evidence=evidence_from_line(lines, line, evidence_limit),
                        metadata={
                            "function": block.name,
                            "complexity": block.complexity,
                            "rank": rank,
                            "end_line": block.endline,
                        },
                    )
                )

            if collector.full:
                collector.truncated = True
                break
            try:
                maintainability = mi_visit(source.content, True)
            except (SyntaxError, ValueError, RecursionError):
                warnings.append(
                    make_warning(
                        self.name,
                        "radon_mi_error",
                        "L'indice de maintenabilité n'a pas pu être calculé.",
                        file_path=source.path,
                    )
                )
                continue

            if maintainability < maintainability_threshold:
                severity = "high" if maintainability < maintainability_threshold / 2 else "medium"
                collector.add(
                    FindingPayload(
                        analyzer=self.name,
                        rule_id="RADON-MI",
                        category="maintainability",
                        severity=severity,
                        confidence="high",
                        title="Maintenabilité faible",
                        message=bounded_text(
                            f"L'indice de maintenabilité du fichier est de "
                            f"{maintainability:.1f}/100 (seuil {maintainability_threshold}).",
                            1000,
                        ),
                        remediation=bounded_text(
                            "Réduire la complexité et améliorer la lisibilité ou la documentation.",
                            1000,
                        ),
                        file_path=source.path,
                        line_start=1,
                        evidence=evidence_from_line(lines, 1, evidence_limit),
                        metadata={"maintainability_index": round(maintainability, 2)},
                    )
                )

        return AnalyzerOutput(
            findings=collector.findings,
            warnings=warnings,
            scanned_paths=scanned_paths,
            truncated=collector.truncated,
        )
