import pytest

from analysis.tests.factories import make_run
from findings.models import Finding
from findings.services.ingest import SENSITIVE_EVIDENCE, store_findings
from findings.services.payloads import FindingPayload
from projects.tests.factories import make_project

pytestmark = pytest.mark.django_db


def payload(**overrides) -> FindingPayload:
    values = {
        "analyzer": "python_ast",
        "rule_id": "PY-EVAL",
        "category": "security",
        "severity": "high",
        "confidence": "medium",
        "title": "Appel à eval()",
        "message": "Message de test.",
        "file_path": "app.py",
        "line_start": 3,
    }
    values.update(overrides)
    return FindingPayload(**values)


def test_store_findings_assigns_relations_and_counts(user):
    project = make_project(user)
    run = make_run(project, user)

    count, counts = store_findings(
        analysis_run_id=run.id,
        project_id=project.id,
        payloads=[payload(), payload(rule_id="PY-EXEC", severity="medium")],
    )

    assert count == 2
    assert counts["high"] == 1
    assert counts["medium"] == 1
    assert set(counts) == {"critical", "high", "medium", "low", "info"}
    stored = Finding.objects.get(rule_id="PY-EVAL")
    assert stored.project_id == project.id
    assert stored.analysis_run_id == run.id


def test_evidence_is_masked(user):
    project = make_project(user)
    run = make_run(project, user)

    store_findings(
        analysis_run_id=run.id,
        project_id=project.id,
        payloads=[payload(evidence='password = "hunter2hunter2"')],
    )

    stored = Finding.objects.get()
    assert "hunter2hunter2" not in stored.evidence
    assert "***" in stored.evidence


def test_sensitive_findings_never_store_evidence_or_metadata(user):
    project = make_project(user)
    run = make_run(project, user)
    secret = "super-secret-value"

    store_findings(
        analysis_run_id=run.id,
        project_id=project.id,
        payloads=[
            payload(
                analyzer="detect_secrets",
                rule_id="SECRET-TEST",
                category="secrets",
                evidence=secret,
                metadata={"secret": secret, "nested": [secret]},
                sensitive=True,
            )
        ],
    )

    stored = Finding.objects.get()
    assert stored.evidence == SENSITIVE_EVIDENCE
    assert stored.metadata == {}
    assert secret not in stored.evidence
    assert secret not in str(stored.metadata)


def test_duplicate_findings_in_one_run_are_ignored(user):
    project = make_project(user)
    run = make_run(project, user)

    count, counts = store_findings(
        analysis_run_id=run.id,
        project_id=project.id,
        payloads=[payload(), payload()],
    )

    assert count == 1
    assert counts["high"] == 1
    assert Finding.objects.count() == 1


def test_fields_are_bounded(user):
    project = make_project(user)
    run = make_run(project, user)

    store_findings(
        analysis_run_id=run.id,
        project_id=project.id,
        payloads=[
            payload(
                title="T" * 500,
                message="M" * 2000,
                remediation="R" * 2000,
                evidence="E" * 100,
                line_start=-4,
                line_end=-1,
            )
        ],
        evidence_max_chars=8,
    )

    stored = Finding.objects.get()
    assert len(stored.title) == 200
    assert len(stored.message) == 1000
    assert len(stored.remediation) == 1000
    assert len(stored.evidence) <= 8
    assert stored.line_start is None
    assert stored.line_end is None
