import pytest
from django.conf import settings

from dashboard.tests.factories import add_findings, make_completed_run, payload
from projects.tests.factories import make_project
from reports.services.builder import (
    BASE_LIMITATIONS,
    DISCLAIMER,
    MAX_LIMITATIONS,
    REPORT_SCHEMA_VERSION,
    REPORT_SCOPE,
    build_report,
)

pytestmark = pytest.mark.django_db


def make_report(user, **kwargs):
    project = make_project(user, name="Projet rapport")
    run = make_completed_run(project, user, **kwargs)
    return project, run


def test_report_counts_come_from_stored_findings_not_cached_count(user):
    project, run = make_report(user, findings_count=99)
    add_findings(
        run,
        project,
        payload(
            rule_id="RPT-CRITICAL",
            severity="critical",
            category="security",
            file_path="app.py",
        ),
        payload(
            rule_id="RPT-LOW-1",
            severity="low",
            category="quality",
            analyzer="radon",
            file_path="web.js",
        ),
        payload(
            rule_id="RPT-LOW-2",
            severity="low",
            category="quality",
            analyzer="radon",
            file_path="web.js",
        ),
    )

    report = build_report(run)

    summary = report["summary"]
    assert summary["findings_total"] == 3
    assert summary["files_with_findings"] == 2
    assert summary["severity_counts"] == {
        "critical": 1,
        "high": 0,
        "medium": 0,
        "low": 2,
        "info": 0,
    }
    assert summary["category_counts"]["security"] == 1
    assert summary["category_counts"]["quality"] == 2
    assert summary["analyzer_counts"] == {"radon": 2, "python_ast": 1}
    assert summary["top_files"] == [
        {"file_path": "web.js", "count": 2},
        {"file_path": "app.py", "count": 1},
    ]


def test_report_only_contains_findings_of_the_requested_run(user):
    project = make_project(user, name="Projet historique")
    first = make_completed_run(project, user)
    second = make_completed_run(project, user)
    add_findings(first, project, payload(rule_id="FIRST", file_path="a.py"))
    add_findings(second, project, payload(rule_id="SECOND", file_path="b.py"))

    first_report = build_report(first)
    second_report = build_report(second)

    assert [finding["rule_id"] for finding in first_report["findings"]] == ["FIRST"]
    assert [finding["rule_id"] for finding in second_report["findings"]] == ["SECOND"]
    assert first_report["analysis"]["id"] == first.id
    assert second_report["analysis"]["id"] == second.id


def test_report_payload_contract_and_finding_fields(user):
    project, run = make_report(user, files_scanned=7, duration_ms=321)
    add_findings(
        run,
        project,
        payload(
            rule_id="RPT-1",
            severity="medium",
            category="reliability",
            analyzer="sonarqube",
            file_path="src/app.py",
            title="Titre du finding",
        ),
    )

    report = build_report(run)

    assert report["schema_version"] == REPORT_SCHEMA_VERSION
    assert report["project"]["id"] == project.id
    assert report["project"]["name"] == "Projet rapport"
    assert report["analysis"]["status"] == "completed"
    assert report["analysis"]["status_label"] == "Terminée"
    assert report["analysis"]["files_scanned"] == 7
    assert report["analysis"]["duration_ms"] == 321
    assert report["limitations"]["scope"] == REPORT_SCOPE
    assert report["limitations"]["generated_on_demand"] is True
    assert report["limitations"]["disclaimer"] == DISCLAIMER
    assert report["limitations"]["analysis_limits"] == {
        "max_findings": settings.ANALYSIS_MAX_FINDINGS,
        "max_findings_per_file": settings.ANALYSIS_MAX_FINDINGS_PER_FILE,
        "max_warnings": settings.ANALYSIS_MAX_WARNINGS,
        "max_evidence_chars": settings.ANALYSIS_EVIDENCE_MAX_CHARS,
    }

    finding = report["findings"][0]
    assert finding["rule_id"] == "RPT-1"
    assert finding["severity"] == "medium"
    assert finding["severity_label"] == "Moyenne"
    assert finding["category_label"] == "Fiabilité"
    assert finding["confidence_label"] == "Moyenne"
    assert finding["analyzer"] == "sonarqube"
    assert finding["file_path"] == "src/app.py"
    assert finding["metadata"] == {}


def test_limitations_include_base_rules_and_analysis_caps(user):
    _, run = make_report(user)

    items = build_report(run)["limitations"]["items"]

    for base in BASE_LIMITATIONS:
        assert base in items
    assert (
        "L'analyse est bornée à "
        f"{settings.ANALYSIS_MAX_FINDINGS} findings, "
        f"{settings.ANALYSIS_MAX_FINDINGS_PER_FILE} par fichier et "
        f"{settings.ANALYSIS_MAX_WARNINGS} avertissements."
    ) in items


def test_limitations_reflect_failed_skipped_and_truncated_analyzers(user):
    _, run = make_report(user)
    run.analyzer_status = {
        "python_ast": {"status": "failed"},
        "javascript": {"status": "skipped", "reason": "no_compatible_files"},
        "sonarqube": {"status": "completed", "truncated": True},
    }
    run.save(update_fields=["analyzer_status"])

    items = build_report(run)["limitations"]["items"]

    assert (
        "L'analyseur Heuristiques AST Python a échoué ; ses résultats sont absents de ce rapport."
        in items
    )
    assert (
        "L'analyseur Heuristiques JavaScript/TypeScript a été ignoré (aucun fichier compatible)."
        in (items)
    )
    assert any(item.startswith("Heuristiques JavaScript/TypeScript : ") for item in items)
    assert any(item.startswith("SonarQube : ") for item in items)
    assert "L'analyseur SonarQube a tronqué ses résultats ; des findings peuvent manquer." in items


def test_limitations_cover_empty_and_truncated_analyses(user):
    _, run = make_report(user, files_scanned=0, truncated=True)
    run.warnings = [{"analyzer": "python_ast", "message": "Avertissement"}]
    run.save(update_fields=["warnings"])

    items = build_report(run)["limitations"]["items"]

    assert (
        "L'analyse a atteint une limite de résultats : des findings ou des avertissements "
        "peuvent manquer."
    ) in items
    assert (
        "Aucun finding n'a été enregistré pour cette analyse ; cela ne garantit pas "
        "l'absence de problème."
    ) in items
    assert (
        "Aucun fichier n'a été comptabilisé comme analysé ; le rapport peut être vide "
        "ou incomplet."
    ) in items
    assert (
        "L'analyse a produit 1 avertissement(s) ; ils ne sont pas tous détaillés dans ce rapport."
        in items
    )


def test_limitations_mention_missing_analyzer_status(user):
    _, run = make_report(user)

    items = build_report(run)["limitations"]["items"]

    assert "Aucun analyseur n'a laissé de statut détaillé dans cette analyse." in items


def test_limitations_are_capped(user):
    _, run = make_report(user)
    run.analyzer_status = {f"custom_{index}": {"status": "failed"} for index in range(60)}
    run.save(update_fields=["analyzer_status"])

    items = build_report(run)["limitations"]["items"]

    assert len(items) == MAX_LIMITATIONS
