from django.db.models import Count, Q
from django.shortcuts import get_object_or_404

from projects.models import Project, ProjectFile


def projects_for_user(user):
    return Project.objects.filter(owner=user)


def get_project_for_user(user, project_id) -> Project:
    return get_object_or_404(projects_for_user(user), pk=project_id)


def project_status_counts(user) -> dict[str, int]:
    return Project.objects.filter(owner=user).aggregate(
        total=Count("id"),
        ready=Count(
            "id",
            filter=Q(import_status=Project.ImportStatus.COMPLETED),
        ),
        importing=Count(
            "id",
            filter=Q(
                import_status__in=[
                    Project.ImportStatus.PENDING,
                    Project.ImportStatus.RUNNING,
                ]
            ),
        ),
        failed=Count(
            "id",
            filter=Q(import_status=Project.ImportStatus.FAILED),
        ),
    )


def files_for_project(
    project: Project,
    *,
    language: str | None = None,
    search: str | None = None,
):
    queryset = ProjectFile.objects.filter(project=project)
    if language:
        queryset = queryset.filter(language=language)
    if search:
        queryset = queryset.filter(path__icontains=search[:100])
    return queryset.order_by("path")


def get_file_for_project(project: Project, file_id) -> ProjectFile:
    return get_object_or_404(ProjectFile.objects.filter(project=project), pk=file_id)


def get_file_by_path(project: Project, path: str) -> ProjectFile | None:
    return ProjectFile.objects.filter(project=project, path=path).first()


def get_file_by_path_or_404(project: Project, path: str) -> ProjectFile:
    return get_object_or_404(ProjectFile.objects.filter(project=project), path=path)
