"""Settings de développement local (jamais utilisés en production)."""

from .base import *  # noqa: F403

DEBUG = env_bool("DJANGO_DEBUG", True)  # noqa: F405
ENABLE_API_DOCS = env_bool("ENABLE_API_DOCS", True)  # noqa: F405

ALLOWED_HOSTS = list(  # noqa: F405
    dict.fromkeys(
        env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,backend")  # noqa: F405
        + ["localhost", "127.0.0.1"]
    )
)
