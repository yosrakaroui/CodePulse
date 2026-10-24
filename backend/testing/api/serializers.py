from rest_framework import serializers

from testing.models import TestRun


class TestRunListSerializer(serializers.ModelSerializer):
    project_id = serializers.UUIDField(read_only=True)
    coverage_percent = serializers.FloatField(read_only=True, allow_null=True)

    class Meta:
        model = TestRun
        fields = (
            "id",
            "project_id",
            "status",
            "framework",
            "command",
            "exit_code",
            "total",
            "passed",
            "failed",
            "skipped",
            "errors",
            "duration_ms",
            "timed_out",
            "coverage_percent",
            "warnings",
            "error_code",
            "error",
            "created_at",
            "started_at",
            "completed_at",
        )
        read_only_fields = fields


class TestRunDetailSerializer(TestRunListSerializer):
    class Meta(TestRunListSerializer.Meta):
        fields = (*TestRunListSerializer.Meta.fields, "output")
        read_only_fields = fields


class TestRunCreateSerializer(serializers.Serializer):
    framework = serializers.ChoiceField(
        choices=TestRun.Framework.choices,
        required=False,
    )

    def validate(self, attrs):
        unknown = sorted(set(self.initial_data.keys()) - {"framework"})
        if unknown:
            raise serializers.ValidationError(
                {"non_field_errors": [f"Champ(s) non autorisé(s) : {', '.join(unknown)}."]}
            )
        return attrs


class TestFrameworkCapabilitySerializer(serializers.Serializer):
    name = serializers.CharField()
    label = serializers.CharField()
    language = serializers.CharField()
    image = serializers.CharField()
    command = serializers.CharField()
    available = serializers.BooleanField()
    reason = serializers.CharField()


class TestCapabilitiesSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    available = serializers.BooleanField()
    frameworks = TestFrameworkCapabilitySerializer(many=True)
    limits = serializers.DictField()
    isolation = serializers.DictField()
    disclaimer = serializers.CharField()
