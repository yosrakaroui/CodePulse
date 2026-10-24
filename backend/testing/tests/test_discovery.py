import json

import pytest

from projects.tests.factories import make_project, make_source
from testing.services.discovery import (
    discover_test_frameworks,
    select_framework,
)
from testing.services.exceptions import UnsupportedFramework

pytestmark = pytest.mark.django_db


def project_with(user, *files):
    return make_project(user, [make_source(path, content) for path, content in files])


def test_pytest_is_detected_from_test_files(user):
    project = project_with(user, ("tests/test_app.py", "def test_ok():\n    assert True\n"))

    discovery = discover_test_frameworks(project)

    assert discovery.frameworks == ("pytest",)
    assert discovery.test_files == 1
    assert discovery.reason == ""


def test_pytest_marker_alone_is_detected(user):
    project = project_with(user, ("conftest.py", "import pytest\n"))

    assert discover_test_frameworks(project).frameworks == ("pytest",)


def test_jest_is_detected_from_package_json(user):
    package = {"devDependencies": {"jest": "^29.7.0"}}
    project = project_with(
        user,
        ("package.json", json.dumps(package)),
        ("src/math.test.js", "test('ok', () => {});\n"),
    )

    discovery = discover_test_frameworks(project)

    assert discovery.frameworks == ("jest",)
    assert discovery.warnings == ()


def test_vitest_script_is_detected(user):
    package = {"scripts": {"test": "vitest run"}}
    project = project_with(
        user,
        ("package.json", json.dumps(package)),
        ("src/math.spec.ts", "import { test } from 'vitest';\n"),
    )

    assert discover_test_frameworks(project).frameworks == ("vitest",)


def test_js_tests_without_metadata_default_to_jest_with_warning(user):
    project = project_with(user, ("math.test.js", "test('ok', () => {});\n"))

    discovery = discover_test_frameworks(project)

    assert discovery.frameworks == ("jest",)
    assert "Jest est proposé par défaut" in discovery.warnings[0]


def test_invalid_package_json_does_not_crash(user):
    project = project_with(
        user,
        ("package.json", "{not-json"),
        ("math.test.js", "test('ok', () => {});\n"),
    )

    discovery = discover_test_frameworks(project)

    assert discovery.frameworks == ("jest",)
    assert any("JSON valide" in warning for warning in discovery.warnings)


def test_project_without_tests_is_rejected(user):
    project = project_with(user, ("app.py", "print('ok')\n"))

    discovery = discover_test_frameworks(project)

    assert discovery.frameworks == ()
    with pytest.raises(UnsupportedFramework) as error:
        select_framework(project, None)
    assert error.value.code == "test_framework_unavailable"


def test_requested_framework_must_be_detected(user):
    project = project_with(user, ("tests/test_app.py", "def test_ok():\n    assert True\n"))

    with pytest.raises(UnsupportedFramework):
        select_framework(project, "jest")


def test_requested_framework_is_selected(user):
    package = {"devDependencies": {"vitest": "^3.0.0"}}
    project = project_with(
        user,
        ("tests/test_app.py", "def test_ok():\n    assert True\n"),
        ("package.json", json.dumps(package)),
        ("math.test.js", "test('ok', () => {});\n"),
    )

    selected, discovery = select_framework(project, "vitest")

    assert selected == "vitest"
    assert discovery.frameworks == ("pytest", "vitest")
