from celery import shared_task

from analysis.services.execution import execute_analysis_run


@shared_task(name="analysis.run_project", max_retries=0)
def run_project_analysis(run_id: str) -> str:
    return execute_analysis_run(run_id)
