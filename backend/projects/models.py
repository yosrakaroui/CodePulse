import uuid

from django.conf import settings
from django.core.validators import RegexValidator
from django.db import models

from projects.validators import gitlab_project_path_validator

SONARQUBE_KEY_VALIDATOR = RegexValidator(
    regex=r"^[A-Za-z0-9_.:-]+$",
    message="La clé de projet SonarQube contient des caractères non autorisés.",
)


class Project(models.Model):
    class SourceType(models.TextChoices):
        MANUAL = "manual", "Manuel"
        ZIP = "zip", "Archive ZIP"
        GIT = "git", "Dépôt Git"
        GITHUB = "github", "GitHub"

    class ImportStatus(models.TextChoices):
        PENDING = "pending", "En attente"
        RUNNING = "running", "En cours"
        COMPLETED = "completed", "Terminé"
        FAILED = "failed", "Échoué"

    id = models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="projects",
        verbose_name="propriétaire",
    )
    name = models.CharField(max_length=120, verbose_name="nom")
    description = models.TextField(blank=True, max_length=2000, verbose_name="description")
    source_type = models.CharField(
        max_length=10,
        choices=SourceType.choices,
        default=SourceType.MANUAL,
        verbose_name="type de source",
    )
    source_url = models.CharField(
        max_length=2048,
        blank=True,
        default="",
        verbose_name="URL source assainie",
    )
    source_ref = models.CharField(
        max_length=255, blank=True, default="", verbose_name="branche source"
    )
    source_repository = models.CharField(
        max_length=300, blank=True, default="", verbose_name="dépôt GitHub"
    )
    import_status = models.CharField(
        max_length=10,
        choices=ImportStatus.choices,
        default=ImportStatus.COMPLETED,
        verbose_name="état de l'import",
    )
    import_error = models.CharField(
        max_length=500,
        blank=True,
        default="",
        verbose_name="erreur d'import",
    )
    sonarqube_project_key = models.CharField(
        max_length=400,
        blank=True,
        default="",
        validators=[SONARQUBE_KEY_VALIDATOR],
        verbose_name="clé de projet SonarQube",
    )
    gitlab_project_path = models.CharField(
        max_length=255,
        blank=True,
        default="",
        validators=[gitlab_project_path_validator],
        verbose_name="chemin de projet GitLab",
    )
    files_count = models.PositiveIntegerField(default=0)
    skipped_files_count = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "projet"
        verbose_name_plural = "projets"
        indexes = [
            models.Index(fields=["owner", "-created_at"], name="proj_owner_created_idx"),
        ]

    def __str__(self) -> str:
        return self.name


class ProjectFile(models.Model):
    project = models.ForeignKey(
        Project,
        on_delete=models.CASCADE,
        related_name="files",
        verbose_name="projet",
    )
    path = models.CharField(max_length=1024, verbose_name="chemin")
    language = models.CharField(max_length=32, verbose_name="langage")
    size = models.PositiveIntegerField(verbose_name="taille en octets")
    sha256 = models.CharField(max_length=64, verbose_name="empreinte SHA-256")
    content = models.TextField(verbose_name="contenu")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["path"]
        verbose_name = "fichier de projet"
        verbose_name_plural = "fichiers de projet"
        constraints = [
            models.UniqueConstraint(fields=["project", "path"], name="projfile_unique_path"),
        ]
        indexes = [
            models.Index(fields=["project", "language"], name="projfile_proj_lang_idx"),
        ]

    def __str__(self) -> str:
        return self.path
