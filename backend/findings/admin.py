from django.contrib import admin

from findings.models import Finding


@admin.register(Finding)
class FindingAdmin(admin.ModelAdmin):
    list_display = (
        "rule_id",
        "severity",
        "analyzer",
        "file_path",
        "line_start",
        "project",
        "analysis_run",
        "created_at",
    )
    list_filter = ("severity", "category", "analyzer", "created_at")
    search_fields = ("rule_id", "title", "file_path", "project__name", "project__owner__email")
    readonly_fields = tuple(field.name for field in Finding._meta.fields)
    date_hierarchy = "created_at"
