import uuid

from django.conf import settings
from django.db import models

from findings.services.payloads import CATEGORY_CHOICES, CONFIDENCE_CHOICES, SEVERITY_CHOICES


class Finding(models.Model):
    id = models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="findings",
        verbose_name="projet",
    )
    analysis_run = models.ForeignKey(
        "analysis.AnalysisRun",
        on_delete=models.CASCADE,
        related_name="findings",
        verbose_name="exécution d'analyse",
    )
    analyzer = models.CharField(max_length=32, verbose_name="analyseur")
    rule_id = models.CharField(max_length=64, verbose_name="règle")
    category = models.CharField(max_length=32, choices=CATEGORY_CHOICES, verbose_name="catégorie")
    severity = models.CharField(max_length=10, choices=SEVERITY_CHOICES, verbose_name="sévérité")
    confidence = models.CharField(
        max_length=10, choices=CONFIDENCE_CHOICES, verbose_name="confiance"
    )
    title = models.CharField(max_length=200, verbose_name="titre")
    message = models.TextField(max_length=1000, verbose_name="message")
    remediation = models.TextField(blank=True, max_length=1000, verbose_name="recommandation")
    file_path = models.CharField(max_length=1024, verbose_name="chemin")
    line_start = models.PositiveIntegerField(null=True, blank=True, verbose_name="ligne de début")
    line_end = models.PositiveIntegerField(null=True, blank=True, verbose_name="ligne de fin")
    column_start = models.PositiveIntegerField(
        null=True, blank=True, verbose_name="colonne de début"
    )
    evidence = models.TextField(blank=True, max_length=1000, verbose_name="extrait masqué")
    fingerprint = models.CharField(max_length=64, verbose_name="empreinte")
    metadata = models.JSONField(default=dict, blank=True, verbose_name="métadonnées")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["file_path", "line_start", "rule_id"]
        verbose_name = "finding"
        verbose_name_plural = "findings"
        constraints = [
            models.UniqueConstraint(
                fields=["analysis_run", "fingerprint"],
                name="finding_unique_fingerprint",
            ),
        ]
        indexes = [
            models.Index(fields=["project", "severity"], name="finding_proj_sev_idx"),
            models.Index(fields=["analysis_run", "severity"], name="finding_run_sev_idx"),
            models.Index(fields=["project", "file_path"], name="finding_proj_file_idx"),
        ]

    def __str__(self) -> str:
        location = f"{self.file_path}:{self.line_start}" if self.line_start else self.file_path
        return f"{self.rule_id} ({location})"


class FindingFavorite(models.Model):
    id = models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="finding_favorites",
        verbose_name="utilisateur",
    )
    finding = models.ForeignKey(
        Finding,
        on_delete=models.CASCADE,
        related_name="favorites",
        verbose_name="finding",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "favori de finding"
        verbose_name_plural = "favoris de findings"
        constraints = [
            models.UniqueConstraint(
                fields=["user", "finding"],
                name="finding_favorite_unique",
            ),
        ]
        indexes = [
            models.Index(fields=["user", "-created_at"], name="finding_fav_user_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.user_id} → {self.finding_id}"
