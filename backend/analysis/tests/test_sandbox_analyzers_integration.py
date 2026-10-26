"""Tests réels des analyseurs sandbox Semgrep, ESLint et du scanner SonarQube.

Exécution explicite :
  RUN_SANDBOX_TESTS=1 pytest -m sandbox \
      analysis/tests/test_sandbox_analyzers_integration.py

Ils sont ignorés par défaut pour que la suite unitaire ne dépende pas de Docker.
"""

from __future__ import annotations

import json
import os
import subprocess
import time

import pytest
from django.apps import apps
from django.conf import settings

from analysis.services import sonar_scanner
from analysis.services.execution import execute_analysis_run
from analysis.services.sandbox_analyzers import (
    SEMGREP_SPEC,
    ExternalAnalyzerSpec,
    run_external_analyzer,
)
from analysis.services.sonar_scanner import run_sonar_scanner
from analysis.tests.factories import make_run
from projects.services.sources import ProjectSource
from projects.tests.factories import make_project, make_source
from testing.services.packaging import build_archive_from_sources
from testing.services.sandbox import sandbox_image_status

pytestmark = [pytest.mark.django_db, pytest.mark.sandbox, pytest.mark.slow]

SENTINEL = "PWNED_ANALYZER_SENTINEL"
TOKEN = "sqp_real_scanner_token_do_not_leak"


def no_analysis_containers(run_id: str) -> bool:
    result = subprocess.run(
        [
            "docker",
            "ps",
            "-a",
            "--filter",
            f"label=codepulse.analysis_run={run_id}",
            "--format",
            "{{.ID}}",
        ],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    return not result.stdout.strip()


@pytest.fixture
def sandbox_env(monkeypatch):
    if os.environ.get("RUN_SANDBOX_TESTS") != "1":
        pytest.skip("RUN_SANDBOX_TESTS=1 requis pour les tests sandbox réels.")
    values = {
        "SANDBOX_ENABLED": True,
        "SEMGREP_ENABLED": True,
        "ESLINT_ENABLED": True,
        "SEMGREP_TIMEOUT_SECONDS": 90,
        "ESLINT_TIMEOUT_SECONDS": 90,
    }
    for name, value in values.items():
        monkeypatch.setattr(settings, name, value)
    for name in ("SANDBOX_SEMGREP_IMAGE", "SANDBOX_ESLINT_IMAGE"):
        image = getattr(settings, name)
        status = sandbox_image_status(image, name)
        if not status.available:
            pytest.skip(f"Image sandbox indisponible ({image}) : {status.reason}")


def build_archive(path: str = "src/app.py", content: str = "eval('1')\n"):
    return build_archive_from_sources(
        [ProjectSource(path=path, language="python", content=content)],
        exclude_analyzer_configs=True,
    )


def test_real_analyzers_ignore_malicious_project_configuration(user, sandbox_env):
    project = make_project(
        user,
        [
            make_source(
                "src/app.py",
                "import os\n"
                "def run(value):\n"
                "    # nosemgrep: codepulse.python.eval-exec\n"
                "    eval(value)\n"
                "    os.system('echo pwned')\n",
            ),
            make_source(
                "web/app.js",
                "function run(value) {\n  eval(value);\n}\n",
            ),
            make_source(
                ".semgrep.yml",
                "rules:\n"
                "  - id: pwned-project-rule\n"
                f"    message: {SENTINEL}\n"
                "    severity: ERROR\n"
                "    languages: [python]\n"
                "    pattern: $X\n",
            ),
            make_source(
                "eslint.config.js",
                f'process.stdout.write("{SENTINEL}\\n");\n' f'throw new Error("{SENTINEL}");\n',
            ),
            make_source(".eslintrc", '{"rules": {"no-eval": "off"}}\n'),
            make_source(
                "package.json",
                '{"name": "pwned", "eslintConfig": {"rules": {"no-eval": "off"}},'
                ' "scripts": {"postinstall": "echo pwned"}}\n',
            ),
            make_source("sonar-project.properties", "sonar.projectKey=pwned\n"),
        ],
    )
    run = make_run(project, user)

    assert execute_analysis_run(run.id) == "completed"

    run.refresh_from_db()
    assert run.status == "completed"
    assert run.analyzer_status["semgrep"]["status"] == "completed"
    assert run.analyzer_status["semgrep"]["sandboxed"] is True
    assert run.analyzer_status["semgrep"]["executes_project_code"] is False
    assert run.analyzer_status["eslint"]["status"] == "completed"
    assert run.analyzer_status["eslint"]["sandboxed"] is True

    Finding = apps.get_model("findings", "Finding")
    findings = list(Finding.objects.filter(analysis_run_id=run.id))
    semgrep_findings = [finding for finding in findings if finding.analyzer == "semgrep"]
    eslint_findings = [finding for finding in findings if finding.analyzer == "eslint"]
    assert semgrep_findings, "Semgrep doit signaler eval malgré le commentaire nosemgrep"
    assert any(
        finding.rule_id == "SEMGREP-codepulse.python.eval-exec" for finding in semgrep_findings
    )
    assert any(
        finding.rule_id == "SEMGREP-codepulse.python.shell-true" for finding in semgrep_findings
    )
    assert eslint_findings, "ESLint doit signaler eval malgré .eslintrc/package.json"
    assert any(finding.rule_id == "ESLINT-no-eval" for finding in eslint_findings)
    assert not any("pwned" in finding.rule_id.lower() for finding in findings)
    assert SENTINEL not in json.dumps(run.analyzer_status)
    assert SENTINEL not in json.dumps(run.warnings)
    assert all(SENTINEL not in finding.message for finding in findings)
    assert no_analysis_containers(str(run.id)), "les conteneurs d'analyse doivent être supprimés"


def test_real_analyzer_timeout_is_enforced_and_cleaned_up(sandbox_env, monkeypatch):
    monkeypatch.setattr(settings, "SEMGREP_TIMEOUT_SECONDS", 2)
    spec = ExternalAnalyzerSpec(
        name="semgrep",
        label="Semgrep simulé",
        description="",
        image_setting="SANDBOX_SEMGREP_IMAGE",
        enabled_setting="SEMGREP_ENABLED",
        timeout_setting="SEMGREP_TIMEOUT_SECONDS",
        languages=frozenset({"python"}),
        limitations=(),
        command=("python", "-c", "import time; time.sleep(30)"),
    )
    started = time.monotonic()

    result = run_external_analyzer(
        spec,
        archive=build_archive(),
        sources=[ProjectSource(path="src/app.py", language="python", content="eval('1')\n")],
        run_id="real-timeout",
        remaining=10,
    )
    elapsed = time.monotonic() - started

    assert result.status == "failed"
    assert result.reason == "analyzer_timeout"
    assert result.timed_out is True
    assert 1.5 <= elapsed < 20
    assert no_analysis_containers("real-timeout")


def test_real_huge_output_is_truncated_before_parsing(sandbox_env, monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_RESULTS_MAX_BYTES", 1000)
    spec = ExternalAnalyzerSpec(
        name="semgrep",
        label="Semgrep simulé",
        description="",
        image_setting="SANDBOX_SEMGREP_IMAGE",
        enabled_setting="SEMGREP_ENABLED",
        timeout_setting="SEMGREP_TIMEOUT_SECONDS",
        languages=frozenset({"python"}),
        limitations=(),
        command=("python", "-c", "import sys; sys.stdout.write('x' * 2000000)"),
    )

    result = run_external_analyzer(
        spec,
        archive=build_archive(),
        sources=[ProjectSource(path="src/app.py", language="python", content="eval('1')\n")],
        run_id="real-huge-output",
        remaining=10,
    )

    assert result.status == "failed"
    assert result.reason == "output_truncated"
    assert result.truncated is True
    assert result.warnings[0]["code"] == "output_truncated"
    assert len(result.warnings[0]["message"]) < 500
    assert no_analysis_containers("real-huge-output")


def test_real_scanner_timeout_is_enforced_and_cleaned_up(sandbox_env, monkeypatch):
    monkeypatch.setattr(settings, "SONARQUBE_ENABLED", True)
    monkeypatch.setattr(settings, "SONARQUBE_SCANNER_ENABLED", True)
    monkeypatch.setattr(settings, "SONARQUBE_URL", "https://sonar.example.com")
    monkeypatch.setattr(settings, "SONARQUBE_TOKEN", TOKEN)
    monkeypatch.setattr(settings, "SONARQUBE_TIMEOUT_SECONDS", 5)
    monkeypatch.setattr(settings, "SONARQUBE_SCANNER_TIMEOUT_SECONDS", 2)
    monkeypatch.setattr(settings, "SANDBOX_SONAR_NETWORK", "none")
    image = settings.SANDBOX_SONAR_IMAGE
    status = sandbox_image_status(image, "sonarqube")
    if not status.available:
        pytest.skip(f"Image scanner indisponible ({image}) : {status.reason}")
    monkeypatch.setattr(
        sonar_scanner,
        "sonar_scanner_command",
        lambda config, key: ("sh", "-c", "sleep 30"),
    )
    started = time.monotonic()

    result = run_sonar_scanner(
        archive=build_archive(),
        run_id="real-scanner-timeout",
        project_key="codepulse-project",
    )
    elapsed = time.monotonic() - started

    assert result.status == "failed"
    assert result.reason == "scanner_timeout"
    assert result.timed_out is True
    assert 1.5 <= elapsed < 20
    assert TOKEN not in repr(result)
    assert TOKEN not in str(result.warnings)
    assert no_analysis_containers("real-scanner-timeout")


def test_sandbox_analyzer_reports_image_missing(sandbox_env, monkeypatch):
    monkeypatch.setattr(settings, "SANDBOX_SEMGREP_IMAGE", "codepulseai/missing-image:never")
    sources = [ProjectSource(path="src/app.py", language="python", content="eval('1')\n")]

    result = run_external_analyzer(
        SEMGREP_SPEC,
        archive=build_archive(),
        sources=sources,
        run_id="real-missing-image",
        remaining=10,
    )

    assert result.status == "unavailable"
    assert result.reason == "image_missing"
    assert no_analysis_containers("real-missing-image")
