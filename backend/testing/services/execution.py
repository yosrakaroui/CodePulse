from __future__ import annotations

import logging
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone

from testing.models import TestRun
from testing.selectors.runs import active_run_for_project
from testing.services.discovery import select_framework
from testing.services.exceptions import (
    SandboxUnavailable,
    SourcePackagingError,
    TestRejected,
    TestRunInProgress,
    UnsupportedFramework,
)
from testing.services.frameworks import spec_for
from testing.services.packaging import build_source_archive
from testing.services.results import INFRA_CODES, parse_test_results, sanitize_output
from testing.services.sandbox import run_in_sandbox
from testing.services.worker_status import worker_sandbox_status

logger = logging.getLogger("codepulse.testing")
STALE_ERROR = "L'exécution a été interrompue ou a dépassé le délai maximal."
PROJECT_NOT_READY_ERROR = "Le projet n'est pas prêt pour une exécution de tests."


def _stale_cutoff(now):
    seconds = max(600, settings.SANDBOX_TIMEOUT_SECONDS + 300)
    return now - timedelta(seconds=seconds)


def expire_stale_runs(project_id, *, now=None) -> int:
    now = now or timezone.now()
    cutoff = _stale_cutoff(now)
    stale = Q(status=TestRun.Status.PENDING, created_at__lt=cutoff) | (
        Q(status=TestRun.Status.RUNNING)
        & (Q(started_at__lt=cutoff) | Q(started_at__isnull=True, created_at__lt=cutoff))
    )
    return (
        TestRun.objects.filter(project_id=project_id)
        .filter(stale)
        .update(
            status=TestRun.Status.FAILED,
            error_code="test_timeout",
            error=STALE_ERROR,
            completed_at=now,
        )
    )


def mark_queue_failure(run: TestRun) -> None:
    TestRun.objects.filter(id=run.id).update(
        status=TestRun.Status.FAILED,
        error_code="test_service_unavailable",
        error="Le service d'exécution des tests est momentanément indisponible.",
        completed_at=timezone.now(),
    )


def _sandbox_unavailable(framework: str) -> None:
    status = worker_sandbox_status(framework)
    if status.available:
        return
    code = "sandbox_disabled" if status.reason == "sandbox_disabled" else "sandbox_unavailable"
    messages = {
        "sandbox_disabled": "La sandbox de tests est désactivée sur cette instance.",
        "docker_unavailable": "Le moteur Docker de la sandbox est inaccessible.",
        "image_missing": "L'image de sandbox requise n'est pas construite sur cette instance.",
        "worker_unavailable": "Le worker de la sandbox ne répond pas.",
    }
    raise SandboxUnavailable(
        messages.get(status.reason, "La sandbox de tests n'est pas disponible."),
        code=code,
    )


def create_test_run(project, user, *, framework: str | None = None) -> TestRun:
    if getattr(project, "import_status", "") != "completed":
        raise TestRejected(
            "Le projet n'est pas prêt : son import doit être terminé.",
            code="project_not_ready",
        )
    if not getattr(project, "files_count", 0):
        raise TestRejected(
            "Le projet ne contient aucun fichier.",
            code="project_empty",
        )

    selected, _discovery = select_framework(project, framework)
    spec = spec_for(selected)
    _sandbox_unavailable(selected)

    expire_stale_runs(project.id)
    active = active_run_for_project(project)
    if active is not None:
        raise TestRunInProgress(active.id)

    try:
        with transaction.atomic():
            return TestRun.objects.create(
                project=project,
                requested_by=user,
                framework=selected,
                command=spec.display_command,
            )
    except IntegrityError as exc:
        active = active_run_for_project(project)
        if active is not None:
            raise TestRunInProgress(active.id) from exc
        raise


def _mark_failed(run_id, *, code: str, message: str, **values) -> str:
    TestRun.objects.filter(id=run_id).update(
        status=TestRun.Status.FAILED,
        error_code=code,
        error=message[:500],
        completed_at=timezone.now(),
        **values,
    )
    return TestRun.Status.FAILED


def _store_result(run: TestRun, *, output: str, parsed, extra_warnings=()) -> str:
    warnings = [*parsed.warnings, *extra_warnings]
    warnings = list(dict.fromkeys(warnings))
    infra_failure = parsed.error_code in INFRA_CODES
    status = TestRun.Status.FAILED if infra_failure else TestRun.Status.COMPLETED
    TestRun.objects.filter(id=run.id).update(
        status=status,
        exit_code=run.exit_code,
        total=parsed.total,
        passed=parsed.passed,
        failed=parsed.failed,
        skipped=parsed.skipped,
        errors=parsed.errors,
        coverage_percent=parsed.coverage_percent,
        output=output,
        warnings=warnings,
        error_code=parsed.error_code,
        error=parsed.error_message[:500],
        timed_out=run.timed_out,
        completed_at=timezone.now(),
    )
    return status


def execute_test_run(run_id) -> str:
    run = TestRun.objects.select_related("project").filter(id=run_id).first()
    if run is None:
        return TestRun.Status.FAILED
    if run.status in (TestRun.Status.COMPLETED, TestRun.Status.FAILED):
        return run.status

    started_at = timezone.now()
    claimed = TestRun.objects.filter(
        id=run.id,
        status=TestRun.Status.PENDING,
    ).update(status=TestRun.Status.RUNNING, started_at=started_at)
    if not claimed:
        return TestRun.objects.values_list("status", flat=True).get(id=run.id)

    project = run.project
    if project.import_status != "completed" or not project.files_count:
        return _mark_failed(
            run.id,
            code="project_not_ready",
            message=PROJECT_NOT_READY_ERROR,
        )

    try:
        archive = build_source_archive(project)
        result = run_in_sandbox(
            run.framework,
            archive,
            run_id=str(run.id),
        )
        run.exit_code = result.exit_code
        run.timed_out = result.timed_out

        combined = result.output
        if result.stderr.strip():
            combined = f"{combined}\n[stderr]\n{result.stderr}"
        sanitized, truncated = sanitize_output(combined)
        warnings = list(archive.warnings)
        if truncated:
            warnings.append("La sortie des tests a été tronquée.")
        if not result.cleaned:
            warnings.append("Le conteneur de test n'a pas pu être supprimé automatiquement.")

        if result.docker_error:
            message = "Le moteur Docker de la sandbox a refusé l'exécution du conteneur."
            if result.exit_code == 125:
                return _mark_failed(
                    run.id,
                    code="sandbox_setup_failed",
                    message=message,
                    output=sanitized,
                    warnings=warnings,
                    exit_code=result.exit_code,
                    duration_ms=result.duration_ms,
                )
            return _mark_failed(
                run.id,
                code="sandbox_unavailable",
                message=message,
                output=sanitized,
                warnings=warnings,
                exit_code=result.exit_code,
                duration_ms=result.duration_ms,
            )

        parsed = parse_test_results(
            run.framework,
            output=result.output,
            exit_code=result.exit_code,
            timed_out=result.timed_out,
        )
        if result.exit_code == 125 and parsed.total == 0:
            parsed = type(parsed)(
                error_code="sandbox_setup_failed",
                error_message="Le conteneur de test n'a pas pu démarrer.",
                warnings=parsed.warnings,
            )

        status = _store_result(run, output=sanitized, parsed=parsed, extra_warnings=warnings)
        TestRun.objects.filter(id=run.id).update(duration_ms=result.duration_ms)
        logger.info(
            "Exécution de tests terminée",
            extra={
                "test_run_id": str(run.id),
                "framework": run.framework,
                "status": status,
                "total": parsed.total,
                "failed": parsed.failed,
            },
        )
        return status
    except (SandboxUnavailable, UnsupportedFramework) as exc:
        return _mark_failed(
            run.id,
            code="sandbox_unavailable",
            message=str(exc) or "La sandbox de tests n'est pas disponible.",
        )
    except SourcePackagingError as exc:
        return _mark_failed(run.id, code=exc.code, message=str(exc))
    except Exception:
        logger.exception(
            "Erreur inattendue pendant l'exécution des tests",
            extra={"test_run_id": str(run.id)},
        )
        return _mark_failed(
            run.id,
            code="test_internal_error",
            message="Une erreur interne est survenue pendant l'exécution des tests.",
        )
