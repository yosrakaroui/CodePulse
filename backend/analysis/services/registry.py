from __future__ import annotations

from dataclasses import dataclass, field

from django.conf import settings

from analysis.services.analyzers.base import Analyzer
from analysis.services.analyzers.javascript import JavaScriptAnalyzer
from analysis.services.analyzers.python_ast import PythonAstAnalyzer
from analysis.services.analyzers.radon_metrics import RadonAnalyzer
from analysis.services.analyzers.secrets import SecretsAnalyzer


@dataclass(frozen=True, slots=True)
class AnalyzerSpec:
    name: str
    label: str
    description: str
    analyzer_class: type
    languages: frozenset[str] | None
    limitations: tuple[str, ...] = field(default_factory=tuple)
    library: str | None = None

    def build(self) -> Analyzer:
        return self.analyzer_class()


ANALYZER_SPECS = (
    AnalyzerSpec(
        name="detect_secrets",
        label="Détection de secrets (detect-secrets)",
        description=(
            "Recherche de clés, jetons et mots de passe par motifs et entropie. "
            "Les valeurs détectées ne sont jamais conservées."
        ),
        analyzer_class=SecretsAnalyzer,
        languages=None,
        limitations=(
            "Détection heuristique sans vérification réseau des clés.",
            "Des exemples, placeholders ou valeurs de test peuvent être signalés.",
            "Le fichier est analysé via une copie temporaire supprimée immédiatement après.",
        ),
        library="detect-secrets",
    ),
    AnalyzerSpec(
        name="python_ast",
        label="Heuristiques AST Python",
        description=(
            "Recherche de motifs à risque dans l'arbre syntaxique Python : eval/exec, "
            "shell, désérialisation, YAML, TLS, SQL dynamique et qualité."
        ),
        analyzer_class=PythonAstAnalyzer,
        languages=frozenset({"python"}),
        limitations=(
            "Le code n'est jamais exécuté ; seule la syntaxe est lue.",
            "Les alias d'imports, la réflexion et les appels indirects ne sont pas résolus.",
            "Chaque résultat est un motif heuristique à vérifier manuellement.",
        ),
        library=None,
    ),
    AnalyzerSpec(
        name="javascript",
        label="Heuristiques JavaScript/TypeScript",
        description=(
            "Détection par expressions régulières de motifs à risque : eval, HTML brut, "
            "commandes système, TLS désactivé et SQL par template."
        ),
        analyzer_class=JavaScriptAnalyzer,
        languages=frozenset({"javascript", "typescript"}),
        limitations=(
            "Analyse ligne par ligne par expressions régulières, sans parseur sémantique.",
            "Commentaires et chaînes de caractères peuvent produire des faux positifs.",
            "Aucun code JavaScript n'est exécuté et aucune configuration de projet n'est chargée.",
        ),
        library=None,
    ),
    AnalyzerSpec(
        name="radon",
        label="Complexité et maintenabilité (radon)",
        description=(
            "Mesure la complexité cyclomatique des fonctions Python et l'indice de "
            "maintenabilité des fichiers."
        ),
        analyzer_class=RadonAnalyzer,
        languages=frozenset({"python"}),
        limitations=(
            "Mesures syntaxiques qui ne tiennent pas compte du contexte métier.",
            "Les seuils sont configurables et produisent des signaux, pas des verdicts.",
        ),
        library="radon",
    ),
)

_SPECS_BY_NAME = {spec.name: spec for spec in ANALYZER_SPECS}


def enabled_specs() -> list[AnalyzerSpec]:
    names = settings.ANALYSIS_ENABLED_ANALYZERS
    return [_SPECS_BY_NAME[name] for name in names if name in _SPECS_BY_NAME]


def spec_by_name(name: str) -> AnalyzerSpec | None:
    return _SPECS_BY_NAME.get(name)
