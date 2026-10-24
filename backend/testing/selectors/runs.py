from django.shortcuts import get_object_or_404

from testing.models import TestRun


def runs_for_project(project, *, status: str | None = None):
    queryset = TestRun.objects.filter(project=project)
    if status:
        queryset = queryset.filter(status=status)
    return queryset


def active_run_for_project(project):
    return TestRun.objects.filter(
        project=project,
        status__in=[TestRun.Status.PENDING, TestRun.Status.RUNNING],
    ).first()


def get_run_for_user(user, run_id) -> TestRun:
    return get_object_or_404(
        TestRun.objects.select_related("project").filter(project__owner=user),
        pk=run_id,
    )
