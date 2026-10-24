from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from django.conf import settings

from analysis.services.analyzers.base import (
    AnalyzerOutput,
    FindingCollector,
    bounded_text,
    evidence_from_line,
)
from findings.services.payloads import FindingPayload
from projects.services.sources import ProjectSource


@dataclass(frozen=True, slots=True)
class _Pattern:
    regex: re.Pattern[str]
    rule_id: str
    title: str
    message: str
    remediation: str
    severity: str
    confidence: str


_PATTERNS = (
    _Pattern(
        re.compile(r"(?<![\w$.])eval\s*\("),
        "JS-EVAL",
        "Appel à eval()",
        "eval() exécute une chaîne comme du code JavaScript.",
        "Remplacer eval() par un traitement explicite ou un parseur de données.",
        "high",
        "medium",
    ),
    _Pattern(
        re.compile(r"\bnew\s+Function\s*\("),
        "JS-NEW-FUNCTION",
        "Construction de fonction dynamique",
        "new Function() construit et exécute du code à partir d'une chaîne.",
        "Éviter la construction de code à l'exécution.",
        "high",
        "medium",
    ),
    _Pattern(
        re.compile(r"\bdangerouslySetInnerHTML\b"),
        "JS-DANGEROUS-HTML",
        "HTML injecté dans React",
        "dangerouslySetInnerHTML contourne l'échappement JSX et peut exposer à une injection HTML.",
        "Éviter cette API ou assainir le HTML avec une bibliothèque dédiée.",
        "high",
        "medium",
    ),
    _Pattern(
        re.compile(r"\.innerHTML\s*="),
        "JS-INNERHTML",
        "Affectation à innerHTML",
        "Une affectation à innerHTML peut interpréter une entrée non fiable comme du HTML.",
        "Utiliser textContent ou assainir la valeur avant insertion.",
        "high",
        "medium",
    ),
    _Pattern(
        re.compile(r"\bdocument\.write(?:ln)?\s*\("),
        "JS-DOCUMENT-WRITE",
        "Écriture directe dans le document",
        "document.write() injecte du contenu dans le document et peut permettre "
        "une injection HTML.",
        "Construire le DOM avec des API sûres.",
        "medium",
        "medium",
    ),
    _Pattern(
        re.compile(r"\.insertAdjacentHTML\s*\("),
        "JS-INSERT-HTML",
        "Insertion de HTML brut",
        "insertAdjacentHTML() interprète la chaîne fournie comme du HTML.",
        "Éviter le HTML brut ou assainir la valeur.",
        "medium",
        "medium",
    ),
    _Pattern(
        re.compile(r"\bchild_process\.(?:exec|execSync)\s*\("),
        "JS-CHILD-PROCESS",
        "Commande système avec child_process",
        "exec/execSync exécute une commande via un shell ; une entrée non filtrée "
        "peut entraîner une injection.",
        "Utiliser spawn/execFile avec des arguments séparés et sans shell.",
        "high",
        "medium",
    ),
    _Pattern(
        re.compile(r"\bexecSync\s*\("),
        "JS-EXEC-SYNC",
        "Commande système execSync",
        "execSync exécute une commande système ; vérifier l'origine des arguments.",
        "Préférer execFileSync/spawnSync avec une liste d'arguments.",
        "medium",
        "low",
    ),
    _Pattern(
        re.compile(r"\brejectUnauthorized\s*:\s*false\b"),
        "JS-TLS-VERIFY",
        "Vérification TLS désactivée",
        "rejectUnauthorized: false désactive la validation du certificat TLS.",
        "Laisser la vérification TLS activée.",
        "high",
        "high",
    ),
    _Pattern(
        re.compile(r"\bNODE_TLS_REJECT_UNAUTHORIZED\s*=\s*[\"']0[\"']"),
        "JS-TLS-VERIFY",
        "Vérification TLS désactivée globalement",
        "NODE_TLS_REJECT_UNAUTHORIZED=0 désactive la validation TLS de tout le processus Node.",
        "Ne jamais désactiver globalement la vérification TLS.",
        "high",
        "high",
    ),
    _Pattern(
        re.compile(r"\bverify\s*:\s*false\b"),
        "JS-TLS-VERIFY",
        "Vérification TLS potentiellement désactivée",
        "verify: false désactive souvent la validation TLS selon la bibliothèque utilisée.",
        "Vérifier la configuration TLS et laisser la validation active.",
        "high",
        "medium",
    ),
    _Pattern(
        re.compile(r"\.(?:query|execute)\s*\(\s*`[^`\n]*\$\{"),
        "JS-SQL-TEMPLATE",
        "Requête SQL construite par template",
        "Une requête SQL construite avec un template interpolé peut permettre une injection.",
        "Utiliser des requêtes paramétrées.",
        "high",
        "medium",
    ),
)


class JavaScriptAnalyzer:
    name = "javascript"
    languages = frozenset({"javascript", "typescript"})

    def analyze(self, files: Sequence[ProjectSource], *, max_findings: int) -> AnalyzerOutput:
        collector = FindingCollector(
            analyzer=self.name,
            max_findings=max_findings,
            per_file_max=settings.ANALYSIS_MAX_FINDINGS_PER_FILE,
        )
        warnings: list[dict] = []
        scanned_paths: list[str] = []
        evidence_limit = settings.ANALYSIS_EVIDENCE_MAX_CHARS

        for source in files:
            if collector.full:
                collector.truncated = True
                break
            scanned_paths.append(source.path)
            lines = source.content.splitlines()
            for index, line in enumerate(lines, start=1):
                if collector.full:
                    collector.truncated = True
                    break
                stripped = line.lstrip()
                if stripped.startswith(("//", "*", "/*")):
                    continue
                matched_rules: set[str] = set()
                for pattern in _PATTERNS:
                    if pattern.rule_id in matched_rules:
                        continue
                    if pattern.rule_id == "JS-EXEC-SYNC" and "JS-CHILD-PROCESS" in matched_rules:
                        continue
                    match = pattern.regex.search(line)
                    if match is None:
                        continue
                    matched_rules.add(pattern.rule_id)
                    collector.add(
                        FindingPayload(
                            analyzer=self.name,
                            rule_id=pattern.rule_id,
                            category="security",
                            severity=pattern.severity,
                            confidence=pattern.confidence,
                            title=pattern.title,
                            message=bounded_text(pattern.message, 1000),
                            remediation=bounded_text(pattern.remediation, 1000),
                            file_path=source.path,
                            line_start=index,
                            column_start=match.start() + 1,
                            evidence=evidence_from_line(lines, index, evidence_limit),
                            metadata={"language": source.language},
                        )
                    )

        return AnalyzerOutput(
            findings=collector.findings,
            warnings=warnings,
            scanned_paths=scanned_paths,
            truncated=collector.truncated,
        )
