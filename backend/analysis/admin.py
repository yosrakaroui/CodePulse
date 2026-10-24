from django.contrib import admin

from analysis.models import AnalysisRun


@admin.register(AnalysisRun)
class AnalysisRunAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "project",
        "status",
        "requested_by",
        "files_scanned",
        "findings_count",
        "truncated",
        "created_at",
    )
    list_filter = ("status", "truncated", "created_at")
    search_fields = ("project__name", "requested_by__email")
    readonly_fields = tuple(field.name for field in AnalysisRun._meta.fields)
    date_hierarchy = "created_at"
