"""Empêche les imports directs de modèles entre modules métier."""

import ast
from pathlib import Path

from django.conf import settings

BASE_DIR = Path(settings.BASE_DIR)


def local_apps() -> list[str]:
    apps = []
    for app in settings.INSTALLED_APPS:
        if app.startswith(("django.", "rest_framework", "drf_", "corsheaders")):
            continue
        if (BASE_DIR / app / "apps.py").is_file():
            apps.append(app)
    return sorted(set(apps))


def python_files(app: str) -> list[Path]:
    return sorted((BASE_DIR / app).rglob("*.py"))


def test_local_apps_are_detected():
    apps = local_apps()

    assert "accounts" in apps
    assert "common" in apps


def test_no_module_imports_another_module_models():
    apps = local_apps()
    violations: list[str] = []

    for app in apps:
        other_apps = [other for other in apps if other != app]
        for path in python_files(app):
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    for other in other_apps:
                        if node.module == f"{other}.models" or node.module.startswith(
                            f"{other}.models."
                        ):
                            violations.append(f"{path}:{node.lineno} importe {node.module}")
                        if node.module == other and any(
                            alias.name == "models" for alias in node.names
                        ):
                            violations.append(f"{path}:{node.lineno} importe {other}.models")
                elif isinstance(node, ast.Import):
                    for alias in node.names:
                        for other in other_apps:
                            if alias.name == f"{other}.models" or alias.name.startswith(
                                f"{other}.models."
                            ):
                                violations.append(f"{path}:{node.lineno} importe {alias.name}")

    assert not violations, "Imports de modèles inter-modules interdits:\n" + "\n".join(violations)


def test_local_modules_follow_required_structure():
    required_dirs = ["api", "services", "selectors", "tests", "migrations"]
    missing: list[str] = []

    for app in local_apps():
        root = BASE_DIR / app
        for directory in required_dirs:
            if not (root / directory).is_dir():
                missing.append(f"{app}/{directory}/")
        if not (root / "tasks.py").is_file():
            missing.append(f"{app}/tasks.py")
        if not (root / "migrations" / "__init__.py").is_file():
            missing.append(f"{app}/migrations/__init__.py")

    assert not missing, "Structure de module incomplète:\n" + "\n".join(missing)
