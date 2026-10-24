from rest_framework import serializers

from findings.models import Finding
from findings.services.payloads import CATEGORY_CHOICES, SEVERITY_CHOICES


class FindingSerializer(serializers.ModelSerializer):
    project_id = serializers.UUIDField(read_only=True)
    analysis_run_id = serializers.UUIDField(read_only=True)
    is_favorite = serializers.BooleanField(read_only=True, default=False)

    class Meta:
        model = Finding
        fields = (
            "id",
            "project_id",
            "analysis_run_id",
            "analyzer",
            "rule_id",
            "category",
            "severity",
            "confidence",
            "title",
            "message",
            "remediation",
            "file_path",
            "line_start",
            "line_end",
            "column_start",
            "evidence",
            "metadata",
            "is_favorite",
            "created_at",
        )
        read_only_fields = fields


class FindingFilterSerializer(serializers.Serializer):
    severity = serializers.ChoiceField(choices=SEVERITY_CHOICES, required=False)
    category = serializers.ChoiceField(choices=CATEGORY_CHOICES, required=False)
    analyzer = serializers.CharField(required=False, allow_blank=True, max_length=32)
    run = serializers.UUIDField(required=False)
    q = serializers.CharField(required=False, allow_blank=True, max_length=200)
    include_history = serializers.BooleanField(required=False, default=False)
    favorites = serializers.BooleanField(required=False, default=False)


class FindingFavoriteSerializer(serializers.Serializer):
    finding_id = serializers.UUIDField()
    is_favorite = serializers.BooleanField()
