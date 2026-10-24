from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import PurePosixPath

from projects.selectors.projects import files_for_project
from testing.services.exceptions import UnsupportedFramework

JS_TEST_SUFFIXES = (
    ".test.js",
    ".test.jsx",
    ".test.ts",
    ".test.tsx",
    ".spec.js",
    ".spec.jsx",
    ".spec.ts",
    ".spec.tsx",
)
PACKAGE_MAX_BYTES = 200_000


@dataclass(frozen=True, slots=True)
class DiscoveryResult:
    frameworks: tuple[str, ...]
    test_files: int
    detected_paths: tuple[str, ...] = ()
    warnings: tuple[str, ...] = field(default_factory=tuple)

    @property
    def reason(self) -> str:
        if self.frameworks:
            return ""
        return "Aucun test pytest, Jest ou Vitest n'a été détecté dans le projet."


def _is_python_test(path: str) -> bool:
    name = PurePosixPath(path).name
    return (name.startswith("test_") and name.endswith(".py")) or name.endswith("_test.py")


def _is_js_test(path: str) -> bool:
    lowered = path.lower()
    if "/__tests__/" in f"/{lowered}" or lowered.startswith("__tests__/"):
        return lowered.endswith((".js", ".jsx", ".ts", ".tsx"))
    return lowered.endswith(JS_TEST_SUFFIXES)


def _python_marker(path: str) -> bool:
    name = PurePosixPath(path).name
    return name == "pytest.ini" or name == "conftest.py"


def _package_metadata(project) -> tuple[dict, list[str]]:
    row = (
        files_for_project(project)
        .filter(path="package.json")
        .values_list("size", "content")
        .first()
    )
    if row is None:
        return {}, []
    size, content = row
    if size > PACKAGE_MAX_BYTES:
        return {}, ["package.json est trop volumineux pour être analysé."]
    try:
        payload = json.loads(content)
    except (TypeError, ValueError):
        return {}, ["package.json n'est pas un JSON valide."]
    if not isinstance(payload, dict):
        return {}, ["package.json ne contient pas un objet JSON."]
    return payload, []


def _js_frameworks(package: dict) -> set[str]:
    dependencies = set()
    for key in ("dependencies", "devDependencies", "peerDependencies", "optionalDependencies"):
        section = package.get(key)
        if isinstance(section, dict):
            dependencies.update(str(name).lower() for name in section)
    scripts = package.get("scripts")
    test_script = ""
    if isinstance(scripts, dict):
        test_script = str(scripts.get("test", "")).lower()

    found = set()
    if "vitest" in dependencies or "vitest" in test_script:
        found.add("vitest")
    if "jest" in dependencies or "jest" in test_script:
        found.add("jest")
    return found


def discover_test_frameworks(project) -> DiscoveryResult:
    paths = list(files_for_project(project).values_list("path", flat=True)[:5000])
    python_tests = [path for path in paths if _is_python_test(path)]
    has_python_marker = any(_python_marker(path) for path in paths)
    js_tests = [path for path in paths if _is_js_test(path)]
    package, warnings = _package_metadata(project)
    js_frameworks = _js_frameworks(package) if package else set()

    frameworks: list[str] = []
    if python_tests or has_python_marker:
        frameworks.append("pytest")
    if "jest" in js_frameworks:
        frameworks.append("jest")
    if "vitest" in js_frameworks:
        frameworks.append("vitest")
    if js_tests and not js_frameworks:
        frameworks.append("jest")
        warnings.append(
            "Aucun framework JavaScript n'est déclaré dans package.json : Jest est proposé "
            "par défaut pour les fichiers de test détectés."
        )

    detected = tuple(sorted(python_tests + js_tests))
    return DiscoveryResult(
        frameworks=tuple(frameworks),
        test_files=len(detected),
        detected_paths=detected[:20],
        warnings=tuple(warnings),
    )


def select_framework(project, requested: str | None) -> tuple[str, DiscoveryResult]:
    discovery = discover_test_frameworks(project)
    if requested:
        if requested not in discovery.frameworks:
            raise_unsupported(discovery)
        return requested, discovery
    if not discovery.frameworks:
        raise_unsupported(discovery)
    return discovery.frameworks[0], discovery


def raise_unsupported(discovery: DiscoveryResult) -> None:
    details = ", ".join(discovery.frameworks) if discovery.frameworks else "aucun"
    raise UnsupportedFramework(
        f"Aucun framework de test compatible n'est disponible (détecté : {details}).",
        code="test_framework_unavailable",
    )
