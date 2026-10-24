import uuid

from django.conf import settings
from django.core.validators import MaxValueValidator
from django.db import models


class TestRun(models.Model):
    __test__ = False

    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        RUNNING = "running", "En cours"
        COMPLETED = "completed", "Terminée"
        FAILED = "failed", "Échouée"

    class Framework(models.TextChoices):
        PYTEST = "pytest", "pytest"
        JEST = "jest", "Jest"
        VITEST = "vitest", "Vitest"

    id = models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="test_runs",
        verbose_name="projet",
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="test_runs",
        verbose_name="demandeur",
    )
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="état",
    )
    framework = models.CharField(
        max_length=12,
        choices=Framework.choices,
        verbose_name="framework",
    )
    command = models.CharField(max_length=300, verbose_name="commande allowlistée")
    exit_code = models.IntegerField(null=True, blank=True, verbose_name="code de sortie")
    total = models.PositiveIntegerField(default=0, verbose_name="tests")
    passed = models.PositiveIntegerField(default=0, verbose_name="réussis")
    failed = models.PositiveIntegerField(default=0, verbose_name="échoués")
    skipped = models.PositiveIntegerField(default=0, verbose_name="ignorés")
    errors = models.PositiveIntegerField(default=0, verbose_name="erreurs")
    duration_ms = models.PositiveIntegerField(null=True, blank=True, verbose_name="durée en ms")
    timed_out = models.BooleanField(default=False, verbose_name="délai dépassé")
    coverage_percent = models.DecimalField(
        max_digits=5,
        decimal_places=2,
        null=True,
        blank=True,
        validators=[MaxValueValidator(100)],
        verbose_name="couverture (%)",
    )
    output = models.TextField(blank=True, default="", verbose_name="sortie assainie")
    warnings = models.JSONField(default=list, blank=True, verbose_name="avertissements")
    error_code = models.CharField(max_length=40, blank=True, default="", verbose_name="code erreur")
    error = models.CharField(max_length=500, blank=True, default="", verbose_name="erreur")
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "exécution de tests"
        verbose_name_plural = "exécutions de tests"
        constraints = [
            models.UniqueConstraint(
                fields=["project"],
                condition=models.Q(status__in=["pending", "running"]),
                name="testing_one_active_per_project",
            ),
        ]
        indexes = [
            models.Index(fields=["project", "-created_at"], name="testing_proj_created_idx"),
            models.Index(fields=["requested_by", "-created_at"], name="testing_user_created_idx"),
        ]

    def __str__(self) -> str:
        return f"Tests {self.id} ({self.framework}, {self.status})"
