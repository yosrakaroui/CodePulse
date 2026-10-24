from celery import shared_task

from testing.services.execution import execute_test_run


@shared_task(name="testing.run_project_tests", max_retries=0)
def run_project_tests(run_id: str) -> str:
    return execute_test_run(run_id)
