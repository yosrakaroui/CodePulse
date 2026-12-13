"""Settings de test : rapides, sans service externe obligatoire sauf PostgreSQL/Redis."""

import os

from .base import *  # noqa: F403

DEBUG = False
TESTING = True
ENABLE_API_DOCS = True

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
CELERY_TASK_ALWAYS_EAGER = True
CELERY_TASK_EAGER_PROPAGATES = True
CELERY_BROKER_URL = os.environ.get("CELERY_BROKER_URL", "redis://localhost:6379/1")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.locmem.LocMemCache",
        "LOCATION": "codepulse-tests",
    }
}
MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.locmem.EmailBackend",
    }
}
LOG_LEVEL = "CRITICAL"
LOGGING["root"]["level"] = LOG_LEVEL  # noqa: F405
for _logger in LOGGING["loggers"].values():  # noqa: F405
    _logger["level"] = LOG_LEVEL
SECURE_SSL_REDIRECT = False

REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {  # noqa: F405
    "auth_login": "1000/min",
    "auth_register": "1000/min",
    "oauth": "1000/hour",
    "github_repo_list": "10000/hour",
    "project_import": "1000/hour",
    "analysis_run": "1000/hour",
    "test_run": "1000/hour",
    "report_download": "1000/hour",
    "gitlab_read": "10000/hour",
    "assistant": "10000/hour",
}
