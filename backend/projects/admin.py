from django.contrib import admin

from projects.models import Project, ProjectFile


@admin.register(Project)
class ProjectAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "owner",
        "source_type",
        "import_status",
        "files_count",
        "skipped_files_count",
        "created_at",
    )
    list_filter = ("source_type", "import_status", "created_at")
    search_fields = ("name", "owner__email", "sonarqube_project_key")
    readonly_fields = (
        "id",
        "files_count",
        "skipped_files_count",
        "import_error",
        "created_at",
        "updated_at",
    )
    date_hierarchy = "created_at"


@admin.register(ProjectFile)
class ProjectFileAdmin(admin.ModelAdmin):
    list_display = ("path", "project", "language", "size", "created_at")
    list_filter = ("language",)
    search_fields = ("path", "project__name", "project__owner__email")
    readonly_fields = ("id", "project", "path", "language", "size", "sha256", "created_at")
