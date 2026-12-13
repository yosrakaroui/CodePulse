"""Settings partagés par tous les environnements."""

from __future__ import annotations

import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[2]


def env_str(name: str, default: str = "") -> str:
    return os.environ.get(name, default)


def env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise RuntimeError(f"La variable d'environnement {name} doit être un entier.") from exc


def env_list(name: str, default: str = "") -> list[str]:
    raw = os.environ.get(name, default)
    return [item.strip() for item in raw.split(",") if item.strip()]


SECRET_KEY = env_str("DJANGO_SECRET_KEY", "insecure-development-key-do-not-use-in-prod")
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1")

APP_VERSION = env_str("APP_VERSION", "0.1.0")
ENABLE_API_DOCS = env_bool("ENABLE_API_DOCS", False)
GOOGLE_OAUTH_CLIENT_ID = env_str("GOOGLE_OAUTH_CLIENT_ID")
GOOGLE_OAUTH_CLIENT_SECRET = env_str("GOOGLE_OAUTH_CLIENT_SECRET")
GITHUB_OAUTH_CLIENT_ID = env_str("GITHUB_OAUTH_CLIENT_ID")
GITHUB_OAUTH_CLIENT_SECRET = env_str("GITHUB_OAUTH_CLIENT_SECRET")
OAUTH_REDIRECT_BASE_URL = (env_str("OAUTH_REDIRECT_BASE_URL") or "http://localhost:8001").rstrip(
    "/"
)
FRONTEND_URL = (env_str("FRONTEND_URL") or "http://localhost:5174").rstrip("/")
GITHUB_TOKEN_ENCRYPTION_KEY = env_str("GITHUB_TOKEN_ENCRYPTION_KEY")
OAUTH_HTTP_TIMEOUT_SECONDS = env_int("OAUTH_HTTP_TIMEOUT_SECONDS", 10)
OAUTH_COOKIE_SECURE = env_bool("OAUTH_COOKIE_SECURE", not DEBUG)

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "corsheaders",
    "rest_framework",
    "rest_framework_simplejwt.token_blacklist",
    "drf_spectacular",
    "common",
    "accounts",
    "projects",
    "analysis",
    "findings",
    "dashboard",
    "testing",
    "reports",
    "integrations",
    "assistant",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "common.middleware.RequestIDMiddleware",
    "corsheaders.middleware.CorsMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    "common.middleware.ErrorEnvelopeMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"
ASGI_APPLICATION = "config.asgi.application"

if env_str("DB_ENGINE", "postgresql") == "sqlite":
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.sqlite3",
            "NAME": BASE_DIR / "db.sqlite3",
        }
    }
else:
    DATABASES = {
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": env_str("POSTGRES_DB", "codepulseai"),
            "USER": env_str("POSTGRES_USER", "codepulseai"),
            "PASSWORD": env_str("POSTGRES_PASSWORD", ""),
            "HOST": env_str("DB_HOST", "localhost"),
            "PORT": env_str("DB_PORT", "5432"),
            "CONN_MAX_AGE": env_int("DB_CONN_MAX_AGE", 60),
            "CONN_HEALTH_CHECKS": True,
            "OPTIONS": {"sslmode": env_str("DB_SSLMODE", "prefer")},
        }
    }

AUTH_USER_MODEL = "accounts.User"

AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

PASSWORD_HASHERS = [
    "django.contrib.auth.hashers.Argon2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2PasswordHasher",
    "django.contrib.auth.hashers.PBKDF2SHA1PasswordHasher",
    "django.contrib.auth.hashers.ScryptPasswordHasher",
]

LANGUAGE_CODE = "fr-fr"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
MEDIA_URL = "media/"
MEDIA_ROOT = BASE_DIR / "media"

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

DATA_UPLOAD_MAX_MEMORY_SIZE = env_int("DATA_UPLOAD_MAX_MEMORY_SIZE", 12 * 1024 * 1024)
DATA_UPLOAD_MAX_NUMBER_FIELDS = 1000
DATA_UPLOAD_MAX_NUMBER_FILES = 10
FILE_UPLOAD_PERMISSIONS = 0o640

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "rest_framework_simplejwt.authentication.JWTAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_PAGINATION_CLASS": "common.pagination.DefaultPagination",
    "PAGE_SIZE": 20,
    "DEFAULT_RENDERER_CLASSES": [
        "rest_framework.renderers.JSONRenderer",
    ],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "EXCEPTION_HANDLER": "common.api.exceptions.api_exception_handler",
    "TEST_REQUEST_DEFAULT_FORMAT": "json",
    "DEFAULT_THROTTLE_RATES": {
        "auth_login": env_str("THROTTLE_AUTH_LOGIN", "10/min"),
        "auth_register": env_str("THROTTLE_AUTH_REGISTER", "5/hour"),
        "oauth": env_str("THROTTLE_OAUTH", "20/hour"),
        "github_repo_list": env_str("THROTTLE_GITHUB_REPO_LIST", "120/hour"),
        "project_import": env_str("THROTTLE_PROJECT_IMPORT", "30/hour"),
        "analysis_run": env_str("THROTTLE_ANALYSIS_RUN", "60/hour"),
        "test_run": env_str("THROTTLE_TEST_RUN", "20/hour"),
        "report_download": env_str("THROTTLE_REPORT_DOWNLOAD", "120/hour"),
        "gitlab_read": env_str("THROTTLE_GITLAB_READ", "240/hour"),
        "assistant": env_str("THROTTLE_ASSISTANT", "30/hour"),
    },
}

SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=env_int("JWT_ACCESS_MINUTES", 15)),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=env_int("JWT_REFRESH_DAYS", 7)),
    "ROTATE_REFRESH_TOKENS": True,
    "BLACKLIST_AFTER_ROTATION": True,
    "UPDATE_LAST_LOGIN": True,
    "ALGORITHM": "HS256",
    "SIGNING_KEY": SECRET_KEY,
    "AUTH_HEADER_TYPES": ("Bearer",),
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "user_id",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "CodePulseAI API",
    "DESCRIPTION": (
        "Analyse statique et qualité du code. Les findings sont des motifs heuristiques "
        "à vérifier, pas des vulnérabilités confirmées."
    ),
    "VERSION": APP_VERSION,
    "SERVE_INCLUDE_SCHEMA": False,
    "COMPONENT_SPLIT_REQUEST": True,
    "ENUM_NAME_OVERRIDES": {
        "RunStatusEnum": "analysis.models.AnalysisRun.Status",
    },
}

CORS_ALLOWED_ORIGINS = env_list(
    "CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://localhost:8080"
)
CORS_ALLOW_CREDENTIALS = True
CORS_ALLOW_HEADERS = [
    "accept",
    "authorization",
    "content-type",
    "x-request-id",
    "x-csrftoken",
]
CORS_EXPOSE_HEADERS = ["Content-Disposition"]
CSRF_TRUSTED_ORIGINS = env_list("DJANGO_CSRF_TRUSTED_ORIGINS")

X_FRAME_OPTIONS = "DENY"
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
CSRF_COOKIE_SAMESITE = "Lax"
SECURE_SSL_REDIRECT = False

REDIS_URL = env_str("REDIS_URL", "redis://localhost:6379/0")
CACHES = {
    "default": {
        "BACKEND": "django.core.cache.backends.redis.RedisCache",
        "LOCATION": REDIS_URL,
        "TIMEOUT": 300,
        "OPTIONS": {
            "socket_connect_timeout": 2,
            "socket_timeout": 2,
        },
    }
}

CELERY_BROKER_URL = env_str("CELERY_BROKER_URL", "redis://localhost:6379/1")
CELERY_RESULT_BACKEND = env_str("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")
CELERY_TASK_ACKS_LATE = True
CELERY_TASK_REJECT_ON_WORKER_LOST = True
CELERY_TASK_TIME_LIMIT = env_int("CELERY_TASK_TIME_LIMIT", 600)
CELERY_TASK_SOFT_TIME_LIMIT = env_int("CELERY_TASK_SOFT_TIME_LIMIT", 540)
CELERY_TASK_TRACK_STARTED = True
CELERY_RESULT_EXPIRES = 3600
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_BROKER_CONNECTION_RETRY_ON_STARTUP = True

MAILERS = {
    "default": {
        "BACKEND": "django.core.mail.backends.console.EmailBackend",
    }
}

LOG_LEVEL = env_str("DJANGO_LOG_LEVEL", "INFO")
LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "json": {"()": "common.logging.JsonFormatter"},
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "formatter": "json",
        },
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django.request": {
            "handlers": ["console"],
            "level": "WARNING",
            "propagate": False,
        },
        "django.server": {
            "handlers": ["console"],
            "level": LOG_LEVEL,
            "propagate": False,
        },
        "codepulse": {
            "handlers": ["console"],
            "level": LOG_LEVEL,
            "propagate": False,
        },
    },
}

# Limites des imports de projets (appliquées de nouveau par les services).
MAX_ZIP_UPLOAD_BYTES = env_int("MAX_ZIP_UPLOAD_BYTES", 10 * 1024 * 1024)
MAX_ZIP_UNCOMPRESSED_BYTES = env_int("MAX_ZIP_UNCOMPRESSED_BYTES", 20 * 1024 * 1024)
MAX_ZIP_FILES = env_int("MAX_ZIP_FILES", 2000)
MAX_ZIP_COMPRESSION_RATIO = env_int("MAX_ZIP_COMPRESSION_RATIO", 100)
MAX_PROJECT_FILE_BYTES = env_int("MAX_PROJECT_FILE_BYTES", 2 * 1024 * 1024)
GIT_CLONE_TIMEOUT_SECONDS = env_int("GIT_CLONE_TIMEOUT_SECONDS", 60)
GIT_CLONE_MAX_BYTES = env_int("GIT_CLONE_MAX_BYTES", 50 * 1024 * 1024)
GIT_MAX_FILES = env_int("GIT_MAX_FILES", 1000)
MAX_SOURCE_FILES = env_int("MAX_SOURCE_FILES", 2000)
MAX_SOURCE_BYTES = env_int("MAX_SOURCE_BYTES", 20 * 1024 * 1024)
GITHUB_ARCHIVE_MAX_BYTES = env_int("GITHUB_ARCHIVE_MAX_BYTES", 25 * 1024 * 1024)
GITHUB_IMPORT_TIMEOUT_SECONDS = env_int("GITHUB_IMPORT_TIMEOUT_SECONDS", 30)
GIT_DNS_TIMEOUT_SECONDS = env_int("GIT_DNS_TIMEOUT_SECONDS", 3)

# Analyse statique (phase 3). Les analyseurs internes n'exécutent jamais le code du projet.
ANALYSIS_ENABLED_ANALYZERS = env_list(
    "ANALYSIS_ENABLED_ANALYZERS",
    "detect_secrets,python_ast,javascript,radon",
)
ANALYSIS_MAX_FINDINGS = env_int("ANALYSIS_MAX_FINDINGS", 500)
ANALYSIS_MAX_FINDINGS_PER_FILE = env_int("ANALYSIS_MAX_FINDINGS_PER_FILE", 50)
ANALYSIS_MAX_WARNINGS = env_int("ANALYSIS_MAX_WARNINGS", 100)
ANALYSIS_EVIDENCE_MAX_CHARS = env_int("ANALYSIS_EVIDENCE_MAX_CHARS", 300)
ANALYSIS_COMPLEXITY_THRESHOLD = env_int("ANALYSIS_COMPLEXITY_THRESHOLD", 10)
ANALYSIS_MAINTAINABILITY_THRESHOLD = env_int("ANALYSIS_MAINTAINABILITY_THRESHOLD", 20)
ANALYSIS_STALE_SECONDS = env_int("ANALYSIS_STALE_SECONDS", 1800)

# Import SonarQube en lecture seule (phase 5) et scanner facultatif exécuté en
# sandbox (désactivé par défaut). Le scanner envoie les sources au serveur configuré.
SONARQUBE_ENABLED = env_bool("SONARQUBE_ENABLED", False)
SONARQUBE_URL = env_str("SONARQUBE_URL", "")
SONARQUBE_TOKEN = env_str("SONARQUBE_TOKEN", "")
SONARQUBE_TIMEOUT_SECONDS = env_int("SONARQUBE_TIMEOUT_SECONDS", 10)
SONARQUBE_MAX_ISSUES = env_int("SONARQUBE_MAX_ISSUES", 200)
SONARQUBE_VERIFY_TLS = env_bool("SONARQUBE_VERIFY_TLS", True)
SONARQUBE_ALLOW_INSECURE_HTTP = env_bool("SONARQUBE_ALLOW_INSECURE_HTTP", False)
SONARQUBE_SCANNER_ENABLED = env_bool("SONARQUBE_SCANNER_ENABLED", False)
SONARQUBE_SCANNER_TIMEOUT_SECONDS = env_int("SONARQUBE_SCANNER_TIMEOUT_SECONDS", 240)
SANDBOX_SONAR_NETWORK = env_str("SANDBOX_SONAR_NETWORK", "codepulseai_sonar")

# Analyseurs externes facultatifs exécutés uniquement dans la sandbox Docker.
SEMGREP_ENABLED = env_bool("SEMGREP_ENABLED", False)
SEMGREP_TIMEOUT_SECONDS = env_int("SEMGREP_TIMEOUT_SECONDS", 120)
ESLINT_ENABLED = env_bool("ESLINT_ENABLED", False)
ESLINT_TIMEOUT_SECONDS = env_int("ESLINT_TIMEOUT_SECONDS", 120)

SANDBOX_ENABLED = env_bool("SANDBOX_ENABLED", False)
SANDBOX_PYTHON_IMAGE = env_str("SANDBOX_PYTHON_IMAGE", "codepulseai/test-python:local")
SANDBOX_NODE_IMAGE = env_str("SANDBOX_NODE_IMAGE", "codepulseai/test-node:local")
SANDBOX_SEMGREP_IMAGE = env_str("SANDBOX_SEMGREP_IMAGE", SANDBOX_PYTHON_IMAGE)
SANDBOX_ESLINT_IMAGE = env_str("SANDBOX_ESLINT_IMAGE", SANDBOX_NODE_IMAGE)
SANDBOX_SONAR_IMAGE = env_str("SANDBOX_SONAR_IMAGE", "codepulseai/sonar-scanner:local")
SANDBOX_TIMEOUT_SECONDS = env_int("SANDBOX_TIMEOUT_SECONDS", 180)
SANDBOX_CPUS = env_str("SANDBOX_CPUS", "1")
SANDBOX_MEMORY_MB = env_int("SANDBOX_MEMORY_MB", 512)
SANDBOX_PIDS_LIMIT = env_int("SANDBOX_PIDS_LIMIT", 256)
SANDBOX_RESULTS_MAX_BYTES = env_int("SANDBOX_RESULTS_MAX_BYTES", 5 * 1024 * 1024)
SANDBOX_LOG_MAX_CHARS = env_int("SANDBOX_LOG_MAX_CHARS", 100_000)
SANDBOX_MAX_SOURCE_FILES = env_int("SANDBOX_MAX_SOURCE_FILES", 2000)
SANDBOX_MAX_SOURCE_BYTES = env_int("SANDBOX_MAX_SOURCE_BYTES", 20 * 1024 * 1024)

# Lecture seule de GitLab (pipelines et déploiements). Désactivée par défaut :
# aucun appel réseau n'est effectué tant que GITLAB_ENABLED n'est pas vrai et que
# GITLAB_TOKEN n'est pas fourni.
GITLAB_ENABLED = env_bool("GITLAB_ENABLED", False)
GITLAB_URL = env_str("GITLAB_URL", "https://gitlab.com")
GITLAB_TOKEN = env_str("GITLAB_TOKEN", "")
GITLAB_ALLOWED_HOSTS = env_list("GITLAB_ALLOWED_HOSTS", "gitlab.com")
GITLAB_TIMEOUT_SECONDS = env_int("GITLAB_TIMEOUT_SECONDS", 10)
GITLAB_VERIFY_TLS = env_bool("GITLAB_VERIFY_TLS", True)
GITLAB_ALLOW_INSECURE_HTTP = env_bool("GITLAB_ALLOW_INSECURE_HTTP", False)
GITLAB_CACHE_SECONDS = env_int("GITLAB_CACHE_SECONDS", 30)
GITLAB_MAX_PAGES = env_int("GITLAB_MAX_PAGES", 5)
GITLAB_PAGE_SIZE = env_int("GITLAB_PAGE_SIZE", 20)
GITLAB_ENRICH_LIMIT = env_int("GITLAB_ENRICH_LIMIT", 10)

# GitHub Actions : consultation des workflows des dépôts GitHub importés.
GITHUB_ACTIONS_ENABLED = env_bool("GITHUB_ACTIONS_ENABLED", True)
GITHUB_TOKEN = env_str("GITHUB_TOKEN", "")

ASSISTANT_ENABLED = env_bool("ASSISTANT_ENABLED", False)
ASSISTANT_PROVIDER = env_str("ASSISTANT_PROVIDER", "openai_compatible")
ASSISTANT_API_KEY = env_str("ASSISTANT_API_KEY", "")
ASSISTANT_BASE_URL = env_str("ASSISTANT_BASE_URL", "")
ASSISTANT_MODEL = env_str("ASSISTANT_MODEL", "")
ASSISTANT_TIMEOUT_SECONDS = env_int("ASSISTANT_TIMEOUT_SECONDS", 30)
ASSISTANT_MAX_OUTPUT_TOKENS = env_int("ASSISTANT_MAX_OUTPUT_TOKENS", 700)
ASSISTANT_MAX_QUESTION_CHARS = env_int("ASSISTANT_MAX_QUESTION_CHARS", 2000)
ASSISTANT_MAX_EXCERPT_LINES = env_int("ASSISTANT_MAX_EXCERPT_LINES", 80)
ASSISTANT_MAX_EXCERPT_CHARS = env_int("ASSISTANT_MAX_EXCERPT_CHARS", 6000)
ASSISTANT_MAX_RESPONSE_CHARS = env_int("ASSISTANT_MAX_RESPONSE_CHARS", 20000)
ASSISTANT_HISTORY_LIMIT = env_int("ASSISTANT_HISTORY_LIMIT", 50)
