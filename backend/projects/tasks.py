import logging

from celery import shared_task
from django.db import transaction

from projects.models import Project, ProjectFile
from projects.services.exceptions import ProjectImportError
from projects.services.git_import import collect_git_repository
from projects.services.project_service import imported_files_to_rows

logger = logging.getLogger("codepulse.projects")


@shared_task(name="projects.import_git", max_retries=0)
def import_git_project(project_id: str) -> str:
    claimed = Project.objects.filter(
        id=project_id,
        source_type=Project.SourceType.GIT,
        import_status__in=[Project.ImportStatus.PENDING, Project.ImportStatus.FAILED],
    ).update(import_status=Project.ImportStatus.RUNNING, import_error="")
    if not claimed:
        return "ignored"

    project = Project.objects.filter(id=project_id).only("id", "source_url").first()
    if project is None:
        return "ignored"

    try:
        files, skipped = collect_git_repository(project.source_url)
        with transaction.atomic():
            ProjectFile.objects.filter(project_id=project.id).delete()
            ProjectFile.objects.bulk_create(
                imported_files_to_rows(project, files),
                batch_size=200,
            )
            Project.objects.filter(id=project.id).update(
                import_status=Project.ImportStatus.COMPLETED,
                import_error="",
                files_count=len(files),
                skipped_files_count=skipped,
            )
    except ProjectImportError as exc:
        Project.objects.filter(id=project.id).update(
            import_status=Project.ImportStatus.FAILED,
            import_error=str(exc)[:500],
        )
        return "failed"
    except Exception:
        logger.exception("Échec inattendu de l'import Git", extra={"project_id": str(project.id)})
        Project.objects.filter(id=project.id).update(
            import_status=Project.ImportStatus.FAILED,
            import_error="L'import du dépôt a échoué pour une raison interne.",
        )
        return "failed"
    return "completed"
