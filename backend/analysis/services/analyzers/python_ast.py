from __future__ import annotations

import ast
from collections.abc import Sequence

from django.conf import settings

from analysis.services.analyzers.base import (
    AnalyzerOutput,
    FindingCollector,
    bounded_text,
    evidence_from_line,
    make_warning,
)
from findings.services.payloads import FindingPayload
from projects.services.sources import ProjectSource

_SAFE_YAML_LOADERS = ("SafeLoader", "CSafeLoader", "BaseLoader")
_UNSAFE_DESERIALIZERS = {
    "pickle.load",
    "pickle.loads",
    "dill.load",
    "dill.loads",
    "cloudpickle.load",
    "cloudpickle.loads",
}


def _dotted_name(node: ast.AST | None) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        base = _dotted_name(node.value)
        return f"{base}.{node.attr}" if base else node.attr
    return ""


def _is_constant(node: ast.AST | None, value: object) -> bool:
    return isinstance(node, ast.Constant) and node.value is value


def _keyword_is(call: ast.Call, name: str, value: object) -> bool:
    return any(
        keyword.arg == name and _is_constant(keyword.value, value) for keyword in call.keywords
    )


def _yaml_loader_is_safe(call: ast.Call) -> bool:
    loader: ast.AST | None = None
    for keyword in call.keywords:
        if keyword.arg == "Loader":
            loader = keyword.value
            break
    if loader is None and len(call.args) >= 2:
        loader = call.args[1]
    return _dotted_name(loader).endswith(_SAFE_YAML_LOADERS)


def _first_argument_is_dynamic(call: ast.Call) -> bool:
    if not call.args:
        return False
    first = call.args[0]
    if isinstance(first, ast.JoinedStr):
        return True
    if isinstance(first, ast.BinOp) and isinstance(first.op, ast.Mod):
        return True
    if isinstance(first, ast.Call) and isinstance(first.func, ast.Attribute):
        return first.func.attr == "format"
    return False


def _is_mutable_default(node: ast.AST) -> bool:
    if isinstance(node, (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)):
        return True
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"list", "dict", "set"}
    )


class PythonAstAnalyzer:
    name = "python_ast"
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

        for source in files:
            if collector.full:
                collector.truncated = True
                break
            scanned_paths.append(source.path)
            lines = source.content.splitlines()
            try:
                tree = ast.parse(source.content, filename=source.path)
            except (SyntaxError, ValueError, RecursionError) as exc:
                warnings.append(
                    make_warning(
                        self.name,
                        "python_syntax_error",
                        "Le fichier Python n'a pas pu être analysé : syntaxe invalide "
                        "ou trop complexe.",
                        file_path=source.path,
                        line=getattr(exc, "lineno", None),
                    )
                )
                continue

            for node in ast.walk(tree):
                if collector.full:
                    collector.truncated = True
                    break
                if isinstance(node, ast.Call):
                    self._inspect_call(node, source, lines, evidence_limit, collector)
                elif isinstance(node, ast.ExceptHandler):
                    self._inspect_except(node, source, lines, evidence_limit, collector)
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    self._inspect_defaults(node, source, lines, evidence_limit, collector)
                elif isinstance(node, ast.Assign):
                    self._inspect_assignment(node, source, lines, evidence_limit, collector)

        return AnalyzerOutput(
            findings=collector.findings,
            warnings=warnings,
            scanned_paths=scanned_paths,
            truncated=collector.truncated,
        )

    def _add(
        self,
        collector: FindingCollector,
        *,
        source: ProjectSource,
        lines: Sequence[str],
        node: ast.AST,
        rule_id: str,
        category: str,
        severity: str,
        confidence: str,
        title: str,
        message: str,
        remediation: str,
        evidence_limit: int,
        metadata: dict | None = None,
    ) -> None:
        line = getattr(node, "lineno", None)
        collector.add(
            FindingPayload(
                analyzer=self.name,
                rule_id=rule_id,
                category=category,
                severity=severity,
                confidence=confidence,
                title=title,
                message=bounded_text(message, 1000),
                remediation=bounded_text(remediation, 1000),
                file_path=source.path,
                line_start=line,
                line_end=getattr(node, "end_lineno", None),
                column_start=(
                    (getattr(node, "col_offset", -1) + 1)
                    if getattr(node, "col_offset", None) is not None
                    else None
                ),
                evidence=evidence_from_line(lines, line, evidence_limit),
                metadata=metadata or {},
            )
        )

    def _inspect_call(
        self,
        call: ast.Call,
        source: ProjectSource,
        lines: Sequence[str],
        evidence_limit: int,
        collector: FindingCollector,
    ) -> None:
        dotted = _dotted_name(call.func)

        if dotted in {"eval", "builtins.eval"}:
            self._add(
                collector,
                source=source,
                lines=lines,
                node=call,
                rule_id="PY-EVAL",
                category="security",
                severity="high",
                confidence="medium",
                title="Appel à eval()",
                message="eval() exécute une chaîne comme du code Python et peut mener à "
                "une exécution arbitraire.",
                remediation="Remplacer eval() par un traitement explicite ou un analyseur "
                "de données dédié.",
                evidence_limit=evidence_limit,
                metadata={"call": dotted},
            )
        elif dotted in {"exec", "builtins.exec"}:
            self._add(
                collector,
                source=source,
                lines=lines,
                node=call,
                rule_id="PY-EXEC",
                category="security",
                severity="high",
                confidence="medium",
                title="Appel à exec()",
                message="exec() exécute du code arbitraire dans le processus courant.",
                remediation="Supprimer exec() du chemin d'exécution ou isoler strictement "
                "le code accepté.",
                evidence_limit=evidence_limit,
                metadata={"call": dotted},
            )
        elif dotted == "__import__":
            self._add(
                collector,
                source=source,
                lines=lines,
                node=call,
                rule_id="PY-DYNAMIC-IMPORT",
                category="security",
                severity="medium",
                confidence="low",
                title="Import dynamique",
                message="__import__() permet de charger un module décidé à l'exécution ; "
                "vérifier la provenance du nom.",
                remediation="Préférer des imports statiques ou une liste blanche de modules.",
                evidence_limit=evidence_limit,
                metadata={"call": dotted},
            )

        if dotted in {"os.system", "os.popen"}:
            self._add(
                collector,
                source=source,
                lines=lines,
                node=call,
                rule_id="PY-OS-COMMAND",
                category="security",
                severity="high",
                confidence="medium",
                title="Commande système via os",
                message=f"{dotted}() passe la commande à un shell ; une entrée non "
                "filtrée peut entraîner une injection.",
                remediation="Utiliser subprocess avec une liste d'arguments et shell=False.",
                evidence_limit=evidence_limit,
                metadata={"call": dotted},
            )
        elif dotted in {"subprocess.getoutput", "subprocess.getstatusoutput"}:
            self._add(
                collector,
                source=source,
                lines=lines,
                node=call,
                rule_id="PY-SUBPROCESS-SHELL",
                category="security",
                severity="medium",
                confidence="medium",
                title="Commande système via un shell",
                message=f"{dotted}() exécute la commande via le shell.",
                remediation="Utiliser subprocess.run avec une liste d'arguments et shell=False.",
                evidence_limit=evidence_limit,
                metadata={"call": dotted},
            )
        elif dotted.startswith("subprocess.") and _keyword_is(call, "shell", True):
            self._add(
                collector,
                source=source,
                lines=lines,
                node=call,
                rule_id="PY-SHELL-TRUE",
                category="security",
                severity="high",
                confidence="medium",
                title="subprocess avec shell=True",
                message="shell=True interprète la commande par un shell ; une entrée non "
                "filtrée peut entraîner une injection.",
                remediation="Passer une liste d'arguments et conserver shell=False.",
                evidence_limit=evidence_limit,
                metadata={"call": dotted},
            )

        if dotted in _UNSAFE_DESERIALIZERS:
            self._add(
                collector,
                source=source,
                lines=lines,
                node=call,
                rule_id="PY-UNSAFE-DESERIALIZATION",
                category="security",
                severity="high",
                confidence="medium",
                title="Désérialisation non sûre",
                message=f"{dotted}() peut exécuter du code lors de la désérialisation "
                "de données non fiables.",
                remediation="Ne pas désérialiser de données non fiables ; préférer JSON "
                "ou un format signé.",
                evidence_limit=evidence_limit,
                metadata={"call": dotted},
            )

        if dotted in {"yaml.load", "yaml.unsafe_load"} and not (
            dotted == "yaml.load" and _yaml_loader_is_safe(call)
        ):
            self._add(
                collector,
                source=source,
                lines=lines,
                node=call,
                rule_id="PY-YAML-LOAD",
                category="security",
                severity="high",
                confidence="medium",
                title="Chargement YAML non sûr",
                message="yaml.load() peut instancier des objets arbitraires si un loader "
                "sûr n'est pas imposé.",
                remediation="Utiliser yaml.safe_load() ou Loader=yaml.SafeLoader.",
                evidence_limit=evidence_limit,
                metadata={"call": dotted},
            )

        if dotted.startswith(("requests.", "httpx.")) and _keyword_is(call, "verify", False):
            self._add(
                collector,
                source=source,
                lines=lines,
                node=call,
                rule_id="PY-TLS-VERIFY",
                category="security",
                severity="high",
                confidence="high",
                title="Vérification TLS désactivée",
                message="verify=False désactive la validation du certificat TLS et expose "
                "à une interception.",
                remediation="Laisser la vérification TLS activée et configurer une autorité "
                "de confiance si nécessaire.",
                evidence_limit=evidence_limit,
                metadata={"call": dotted},
            )

        if dotted == "tempfile.mktemp":
            self._add(
                collector,
                source=source,
                lines=lines,
                node=call,
                rule_id="PY-MKTEMP",
                category="security",
                severity="medium",
                confidence="high",
                title="Fichier temporaire prédictible",
                message="tempfile.mktemp() est sujet à une course entre le nommage et la "
                "création du fichier.",
                remediation="Utiliser tempfile.NamedTemporaryFile() ou tempfile.mkstemp().",
                evidence_limit=evidence_limit,
                metadata={"call": dotted},
            )

        if dotted.endswith((".execute", ".executemany", ".raw")) and _first_argument_is_dynamic(
            call
        ):
            self._add(
                collector,
                source=source,
                lines=lines,
                node=call,
                rule_id="PY-SQL-DYNAMIC",
                category="security",
                severity="high",
                confidence="medium",
                title="Requête SQL construite dynamiquement",
                message="La requête SQL est construite par interpolation ; une entrée non "
                "filtrée peut entraîner une injection.",
                remediation="Utiliser des paramètres de requête (placeholders) plutôt qu'une "
                "chaîne interpolée.",
                evidence_limit=evidence_limit,
                metadata={"method": dotted.rsplit(".", 1)[-1]},
            )

    def _inspect_except(
        self,
        handler: ast.ExceptHandler,
        source: ProjectSource,
        lines: Sequence[str],
        evidence_limit: int,
        collector: FindingCollector,
    ) -> None:
        if handler.type is None:
            self._add(
                collector,
                source=source,
                lines=lines,
                node=handler,
                rule_id="PY-BARE-EXCEPT",
                category="quality",
                severity="low",
                confidence="high",
                title="except sans exception nommée",
                message="Un except nu capture aussi les interruptions système et masque "
                "des erreurs inattendues.",
                remediation="Capturer explicitement les exceptions attendues.",
                evidence_limit=evidence_limit,
            )
            return

        if (
            _dotted_name(handler.type) in {"Exception", "BaseException"}
            and len(handler.body) == 1
            and isinstance(handler.body[0], ast.Pass)
        ):
            self._add(
                collector,
                source=source,
                lines=lines,
                node=handler,
                rule_id="PY-EXCEPT-PASS",
                category="quality",
                severity="low",
                confidence="high",
                title="Exception ignorée silencieusement",
                message="L'exception est capturée puis ignorée sans trace ni traitement.",
                remediation="Journaliser l'erreur ou laisser l'exception remonter.",
                evidence_limit=evidence_limit,
            )

    def _inspect_defaults(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        source: ProjectSource,
        lines: Sequence[str],
        evidence_limit: int,
        collector: FindingCollector,
    ) -> None:
        defaults = list(node.args.defaults) + [
            default for default in node.args.kw_defaults if default is not None
        ]
        mutable = [default for default in defaults if _is_mutable_default(default)]
        if not mutable:
            return
        self._add(
            collector,
            source=source,
            lines=lines,
            node=node,
            rule_id="PY-MUTABLE-DEFAULT",
            category="quality",
            severity="low",
            confidence="high",
            title="Argument par défaut modifiable",
            message=f"La fonction {node.name} utilise un objet modifiable comme valeur par défaut.",
            remediation="Utiliser None comme défaut puis créer l'objet dans le corps de "
            "la fonction.",
            evidence_limit=evidence_limit,
            metadata={"function": node.name, "mutable_defaults": len(mutable)},
        )

    def _inspect_assignment(
        self,
        node: ast.Assign,
        source: ProjectSource,
        lines: Sequence[str],
        evidence_limit: int,
        collector: FindingCollector,
    ) -> None:
        targets_verify = any(
            isinstance(target, ast.Attribute) and target.attr == "verify" for target in node.targets
        )
        if targets_verify and _is_constant(node.value, False):
            self._add(
                collector,
                source=source,
                lines=lines,
                node=node,
                rule_id="PY-TLS-VERIFY",
                category="security",
                severity="high",
                confidence="high",
                title="Vérification TLS désactivée",
                message="Une propriété verify a été affectée à False, ce qui désactive "
                "la validation TLS.",
                remediation="Laisser la vérification TLS activée.",
                evidence_limit=evidence_limit,
            )
