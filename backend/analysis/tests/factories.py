from analysis.models import AnalysisRun


def make_run(project, user, *, status: str = AnalysisRun.Status.PENDING, **kwargs) -> AnalysisRun:
    return AnalysisRun.objects.create(
        project=project,
        requested_by=user,
        status=status,
        **kwargs,
    )
