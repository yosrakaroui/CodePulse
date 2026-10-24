from django.contrib import admin

from testing.models import TestRun


@admin.register(TestRun)
class TestRunAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "project",
        "framework",
        "status",
        "passed",
        "failed",
        "skipped",
        "exit_code",
        "timed_out",
        "created_at",
    )
    list_filter = ("status", "framework", "timed_out", "created_at")
    search_fields = ("project__name", "requested_by__email")
    readonly_fields = tuple(field.name for field in TestRun._meta.fields)
    date_hierarchy = "created_at"
