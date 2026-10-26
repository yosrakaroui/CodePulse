from __future__ import annotations

import re

from django.core.validators import RegexValidator

GITLAB_PROJECT_PATH_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]*(/[A-Za-z0-9][A-Za-z0-9_.-]*)*$"
GITLAB_PROJECT_PATH_RE = re.compile(GITLAB_PROJECT_PATH_PATTERN)

gitlab_project_path_validator = RegexValidator(
    regex=GITLAB_PROJECT_PATH_RE,
    message=(
        "Le chemin de projet GitLab doit être au format groupe/projet, "
        "sans schéma, sans espace et sans segment vide."
    ),
)


def is_valid_gitlab_project_path(value: str) -> bool:
    candidate = (value or "").strip()
    if not candidate or len(candidate) > 255:
        return False
    return bool(GITLAB_PROJECT_PATH_RE.fullmatch(candidate))
