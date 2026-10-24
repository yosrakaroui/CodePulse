from testing.models import TestRun


def make_test_run(project, user, *, framework: str = "pytest", **kwargs) -> TestRun:
    return TestRun.objects.create(
        project=project,
        requested_by=user,
        framework=framework,
        command=f"commande {framework}",
        **kwargs,
    )
