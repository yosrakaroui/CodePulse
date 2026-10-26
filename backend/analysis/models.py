import uuid

from django.conf import settings
from django.db import models


class AnalysisRun(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "En attente"
        RUNNING = "running", "En cours"
        COMPLETED = "completed", "Terminée"
        FAILED = "failed", "Échouée"

    id = models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="analysis_runs",
        verbose_name="projet",
    )
    requested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="analysis_runs",
        verbose_name="demandeur",
    )
    status = models.CharField(
        max_length=12,
        choices=Status.choices,
        default=Status.PENDING,
        verbose_name="état",
    )
    requested_analyzers = models.JSONField(
        default=list,
        blank=True,
        verbose_name="analyseurs demandés",
    )
    analyzer_status = models.JSONField(default=dict, blank=True, verbose_name="état des analyseurs")
    severity_counts = models.JSONField(
        default=dict, blank=True, verbose_name="comptes par sévérité"
    )
    warnings = models.JSONField(default=list, blank=True, verbose_name="avertissements")
    files_scanned = models.PositiveIntegerField(default=0, verbose_name="fichiers analysés")
    findings_count = models.PositiveIntegerField(default=0, verbose_name="findings")
    truncated = models.BooleanField(default=False, verbose_name="résultats tronqués")
    error = models.CharField(max_length=500, blank=True, default="", verbose_name="erreur")
    duration_ms = models.PositiveIntegerField(null=True, blank=True, verbose_name="durée en ms")
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "exécution d'analyse"
        verbose_name_plural = "exécutions d'analyse"
        constraints = [
            models.UniqueConstraint(
                fields=["project"],
                condition=models.Q(status__in=["pending", "running"]),
                name="analysis_one_active_per_project",
            ),
        ]
        indexes = [
            models.Index(fields=["project", "-created_at"], name="analysis_proj_created_idx"),
            models.Index(fields=["requested_by", "-created_at"], name="analysis_user_created_idx"),
        ]

    def __str__(self) -> str:
        return f"Analyse {self.id} ({self.status})"
