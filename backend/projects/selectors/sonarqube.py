from projects.models import Project


def project_sonarqube_key(project_id) -> str:
    key = (
        Project.objects.filter(pk=project_id)
        .values_list("sonarqube_project_key", flat=True)
        .first()
    )
    return (key or "").strip()
