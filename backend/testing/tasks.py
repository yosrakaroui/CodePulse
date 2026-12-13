from celery import shared_task
from django.conf import settings

from testing.services.execution import execute_test_run
from testing.services.sandbox import sandbox_image_status, sandbox_status


@shared_task(name="testing.run_project_tests", max_retries=0)
def run_project_tests(run_id: str) -> str:
    return execute_test_run(run_id)


@shared_task(name="testing.check_sandbox_status", max_retries=0)
def check_sandbox_status(framework: str) -> dict:
    status = sandbox_status(framework)
    return {
        "framework": status.framework,
        "available": status.available,
        "reason": status.reason,
        "image": status.image,
    }


@shared_task(name="testing.check_sandbox_image_status", max_retries=0)
def check_sandbox_image_status(analyzer: str, image: str) -> dict:
    allowed_images = {
        "semgrep": "SANDBOX_SEMGREP_IMAGE",
        "eslint": "SANDBOX_ESLINT_IMAGE",
        "sonarqube": "SANDBOX_SONAR_IMAGE",
    }
    setting_name = allowed_images.get(analyzer)
    if setting_name is None or image != getattr(settings, setting_name):
        status = sandbox_image_status("", analyzer)
    else:
        status = sandbox_image_status(image, analyzer)
    return {
        "framework": status.framework,
        "available": status.available,
        "reason": status.reason,
        "image": status.image,
    }
