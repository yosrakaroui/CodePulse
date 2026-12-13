from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from rest_framework import serializers

from projects.models import Project, ProjectFile
from projects.services.exceptions import ProjectImportError
from projects.services.git_url import validate_git_url
from projects.services.naming import sanitize_project_name
from projects.validators import gitlab_project_path_validator


class ProjectSerializer(serializers.ModelSerializer):
    class Meta:
        model = Project
        fields = (
            "id",
            "name",
            "description",
            "source_type",
            "source_url",
            "source_ref",
            "source_repository",
            "import_status",
            "import_error",
            "sonarqube_project_key",
            "gitlab_project_path",
            "files_count",
            "skipped_files_count",
            "created_at",
            "updated_at",
        )
        read_only_fields = (
            "id",
            "source_type",
            "source_url",
            "source_ref",
            "source_repository",
            "import_status",
            "import_error",
            "files_count",
            "skipped_files_count",
            "created_at",
            "updated_at",
        )

    def validate_name(self, value: str) -> str:
        cleaned = sanitize_project_name(value, "")
        if not cleaned:
            raise serializers.ValidationError("Le nom du projet est requis.")
        return cleaned

    def validate_gitlab_project_path(self, value: str) -> str:
        cleaned = (value or "").strip()
        if not cleaned:
            return ""
        try:
            gitlab_project_path_validator(cleaned)
        except DjangoValidationError as exc:
            raise serializers.ValidationError(list(exc.messages)) from exc
        return cleaned


class ProjectFileSerializer(serializers.ModelSerializer):
    class Meta:
        model = ProjectFile
        fields = ("id", "path", "language", "size", "sha256", "created_at")
        read_only_fields = fields


class ProjectFileContentSerializer(ProjectFileSerializer):
    class Meta(ProjectFileSerializer.Meta):
        fields = (*ProjectFileSerializer.Meta.fields, "content")
        read_only_fields = fields


class ZipImportSerializer(serializers.Serializer):
    file = serializers.FileField()
    name = serializers.CharField(required=False, allow_blank=True, max_length=120)
    description = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def validate_file(self, value):
        if value.size is not None and value.size > settings.MAX_ZIP_UPLOAD_BYTES:
            raise serializers.ValidationError("L'archive dépasse la taille maximale autorisée.")
        return value


class GitImportSerializer(serializers.Serializer):
    url = serializers.CharField(max_length=2048)
    name = serializers.CharField(required=False, allow_blank=True, max_length=120)
    description = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def validate_url(self, value: str) -> str:
        try:
            return validate_git_url(value)
        except ProjectImportError as exc:
            raise serializers.ValidationError(str(exc)) from exc


class GitHubImportSerializer(serializers.Serializer):
    url = serializers.CharField(max_length=300)
    ref = serializers.CharField(required=False, allow_blank=True, max_length=255)
    name = serializers.CharField(required=False, allow_blank=True, max_length=120)
    description = serializers.CharField(required=False, allow_blank=True, max_length=2000)

    def validate(self, attrs):
        from projects.services.github_import import parse_github_url, validate_ref

        try:
            parse_github_url(attrs["url"])
            attrs["ref"] = validate_ref(attrs.get("ref", ""))
        except ProjectImportError as exc:
            raise serializers.ValidationError({"url": str(exc)}) from exc
        return attrs
