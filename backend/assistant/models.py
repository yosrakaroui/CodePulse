import uuid

from django.conf import settings
from django.db import models


class AIMessage(models.Model):
    class Kind(models.TextChoices):
        EXPLAIN_FINDING = "explain_finding", "Explication de finding"
        PROPOSE_FIX = "propose_fix", "Proposition de correction"
        EXPLAIN_SNIPPET = "explain_snippet", "Explication d'extrait"
        PROJECT_QUESTION = "project_question", "Question sur le projet"

    id = models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="assistant_messages",
        verbose_name="utilisateur",
    )
    project = models.ForeignKey(
        "projects.Project",
        on_delete=models.CASCADE,
        related_name="assistant_messages",
        verbose_name="projet",
    )
    finding = models.ForeignKey(
        "findings.Finding",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assistant_messages",
        verbose_name="finding",
    )
    kind = models.CharField(max_length=32, choices=Kind.choices, verbose_name="type")
    prompt = models.TextField(max_length=2000, verbose_name="question")
    response = models.TextField(verbose_name="réponse")
    provider = models.CharField(max_length=32, verbose_name="fournisseur")
    model = models.CharField(max_length=120, verbose_name="modèle")
    truncated = models.BooleanField(default=False, verbose_name="réponse tronquée")
    file_path = models.CharField(max_length=1024, blank=True, default="", verbose_name="chemin")
    line_start = models.PositiveIntegerField(null=True, blank=True, verbose_name="ligne de début")
    line_end = models.PositiveIntegerField(null=True, blank=True, verbose_name="ligne de fin")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        verbose_name = "message d'assistant"
        verbose_name_plural = "messages d'assistant"
        indexes = [
            models.Index(fields=["user", "project", "-created_at"], name="ai_msg_user_proj_idx"),
            models.Index(fields=["project", "-created_at"], name="ai_msg_proj_created_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.kind} ({self.project_id})"
