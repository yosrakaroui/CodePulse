from rest_framework import serializers

from assistant.models import AIMessage


class AssistantStatusSerializer(serializers.Serializer):
    enabled = serializers.BooleanField()
    configured = serializers.BooleanField()
    reason = serializers.CharField(allow_blank=True)
    message = serializers.CharField(allow_blank=True)
    provider = serializers.CharField(allow_blank=True)
    base_url = serializers.CharField(allow_blank=True)
    model = serializers.CharField(allow_blank=True)
    token_configured = serializers.BooleanField()
    timeout_seconds = serializers.IntegerField()


class FindingActionRequestSerializer(serializers.Serializer):
    question = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=4000,
        trim_whitespace=True,
    )


class SnippetRequestSerializer(serializers.Serializer):
    file_path = serializers.CharField(max_length=1024, trim_whitespace=True)
    line_start = serializers.IntegerField(required=False, min_value=1)
    line_end = serializers.IntegerField(required=False, min_value=1)
    question = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=4000,
        trim_whitespace=True,
    )

    def validate_file_path(self, value: str) -> str:
        cleaned = value.strip().replace("\\", "/")
        if (
            not cleaned
            or cleaned.startswith("/")
            or len(cleaned) > 1024
            or any(segment in {"", ".", ".."} for segment in cleaned.split("/"))
        ):
            raise serializers.ValidationError("Le chemin de fichier est invalide.")
        return cleaned

    def validate(self, attrs):
        line_start = attrs.get("line_start")
        line_end = attrs.get("line_end")
        if line_start is not None and line_end is not None and line_end < line_start:
            raise serializers.ValidationError(
                {"line_end": ["La ligne de fin précède la ligne de début."]}
            )
        return attrs


class ProjectQuestionRequestSerializer(serializers.Serializer):
    question = serializers.CharField(max_length=4000, trim_whitespace=True)


class AIMessageSerializer(serializers.ModelSerializer):
    project_id = serializers.UUIDField(read_only=True)
    finding_id = serializers.UUIDField(read_only=True, allow_null=True)

    class Meta:
        model = AIMessage
        fields = [
            "id",
            "project_id",
            "finding_id",
            "kind",
            "prompt",
            "response",
            "provider",
            "model",
            "truncated",
            "file_path",
            "line_start",
            "line_end",
            "created_at",
        ]


class AssistantHistorySerializer(serializers.Serializer):
    count = serializers.IntegerField()
    limit = serializers.IntegerField()
    results = AIMessageSerializer(many=True)
