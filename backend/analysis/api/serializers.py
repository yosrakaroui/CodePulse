from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from analysis.models import AnalysisRun
from analysis.services.capabilities import available_analyzer_names


@extend_schema_field(
    {
        "type": "object",
        "description": (
            "Statut par analyseur. Les analyseurs sandbox ajoutent sandboxed, "
            "executes_project_code et, pour SonarQube, le détail scanner."
        ),
        "additionalProperties": {},
    }
)
class AnalyzerStatusField(serializers.JSONField):
    pass


class AnalysisRunSerializer(serializers.ModelSerializer):
    project_id = serializers.UUIDField(read_only=True)
    analyzer_status = AnalyzerStatusField(read_only=True)

    class Meta:
        model = AnalysisRun
        fields = (
            "id",
            "project_id",
            "status",
            "requested_analyzers",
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


class AnalysisRunCreateSerializer(serializers.Serializer):
    analyzers = serializers.ListField(
        child=serializers.CharField(max_length=32, trim_whitespace=True),
        required=False,
        allow_empty=False,
        max_length=32,
    )

    def validate_analyzers(self, value: list[str]) -> list[str]:
        names: list[str] = []
        for raw_name in value:
            name = raw_name.strip()
            if not name:
                raise serializers.ValidationError("Un nom d'analyseur ne peut pas être vide.")
            if name not in names:
                names.append(name)

        available = set(available_analyzer_names())
        unavailable = [name for name in names if name not in available]
        if unavailable:
            raise serializers.ValidationError(
                "Analyseur non disponible pour cette instance : " f"{', '.join(unavailable)}."
            )
        return names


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
    sandboxed = serializers.BooleanField()
    version = serializers.CharField(allow_null=True)
    limitations = serializers.ListField(child=serializers.CharField())
    reason = serializers.CharField(allow_blank=True)


class AnalysisCapabilitiesSerializer(serializers.Serializer):
    analyzers = AnalyzerCapabilitySerializer(many=True)
    enabled_analyzers = serializers.ListField(child=serializers.CharField())
    limits = serializers.DictField()
    execution = serializers.DictField()
    disclaimer = serializers.CharField()
