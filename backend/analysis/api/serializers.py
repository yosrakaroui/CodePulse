from rest_framework import serializers

from analysis.models import AnalysisRun


class AnalysisRunSerializer(serializers.ModelSerializer):
    project_id = serializers.UUIDField(read_only=True)

    class Meta:
        model = AnalysisRun
        fields = (
            "id",
            "project_id",
            "status",
            "analyzer_status",
            "severity_counts",
            "warnings",
            "files_scanned",
            "findings_count",
            "truncated",
            "error",
            "duration_ms",
            "created_at",
            "started_at",
            "completed_at",
        )
        read_only_fields = fields


class AnalyzerCapabilitySerializer(serializers.Serializer):
    name = serializers.CharField()
    label = serializers.CharField()
    description = serializers.CharField()
    kind = serializers.ChoiceField(choices=["builtin", "external"])
    enabled = serializers.BooleanField()
    available = serializers.BooleanField()
    languages = serializers.ListField(child=serializers.CharField())
    applies_to_all_files = serializers.BooleanField()
    requires_network = serializers.BooleanField()
    executes_project_code = serializers.BooleanField()
    version = serializers.CharField(allow_null=True)
    limitations = serializers.ListField(child=serializers.CharField())
    reason = serializers.CharField(allow_blank=True)


class AnalysisCapabilitiesSerializer(serializers.Serializer):
    analyzers = AnalyzerCapabilitySerializer(many=True)
    enabled_analyzers = serializers.ListField(child=serializers.CharField())
    limits = serializers.DictField()
    execution = serializers.DictField()
    disclaimer = serializers.CharField()
