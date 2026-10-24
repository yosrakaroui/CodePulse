import logging

from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from common.api.exceptions import error_body
from projects.api.serializers import (
    GitImportSerializer,
    ProjectFileContentSerializer,
    ProjectFileSerializer,
    ProjectSerializer,
    ZipImportSerializer,
)
from projects.models import Project
from projects.selectors.projects import (
    files_for_project,
    get_file_for_project,
    get_project_for_user,
    projects_for_user,
)
from projects.services.exceptions import ImportRejected
from projects.services.project_service import create_pending_git_project
from projects.services.zip_import import import_zip
from projects.tasks import import_git_project

logger = logging.getLogger("codepulse.projects")


class ProjectListCreateView(generics.ListCreateAPIView):
    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return projects_for_user(self.request.user)

    def perform_create(self, serializer):
        serializer.save(
            owner=self.request.user,
            source_type=Project.SourceType.MANUAL,
            import_status=Project.ImportStatus.COMPLETED,
        )


class ProjectDetailView(generics.RetrieveUpdateDestroyAPIView):
    serializer_class = ProjectSerializer
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "patch", "delete", "head", "options"]

    def get_queryset(self):
        return projects_for_user(self.request.user)


class ProjectFileListView(generics.ListAPIView):
    serializer_class = ProjectFileSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        project = get_project_for_user(self.request.user, self.kwargs["pk"])
        return files_for_project(
            project,
            language=self.request.query_params.get("language"),
            search=self.request.query_params.get("q"),
        )


class ProjectFileDetailView(generics.RetrieveAPIView):
    serializer_class = ProjectFileContentSerializer
    permission_classes = [IsAuthenticated]

    def get_object(self):
        project = get_project_for_user(self.request.user, self.kwargs["pk"])
        return get_file_for_project(project, self.kwargs["file_id"])

    def retrieve(self, request, *args, **kwargs):
        response = super().retrieve(request, *args, **kwargs)
        response["Cache-Control"] = "private, no-store"
        response["X-Content-Type-Options"] = "nosniff"
        return response


class ZipImportView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "project_import"

    @extend_schema(request=ZipImportSerializer, responses={201: ProjectSerializer})
    def post(self, request):
        serializer = ZipImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            project = import_zip(
                owner=request.user,
                upload=serializer.validated_data["file"],
                name=serializer.validated_data.get("name", ""),
                description=serializer.validated_data.get("description", ""),
            )
        except ImportRejected as exc:
            raise DRFValidationError({"file": [str(exc)]}) from exc
        return Response(ProjectSerializer(project).data, status=status.HTTP_201_CREATED)


class GitImportView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "project_import"

    @extend_schema(request=GitImportSerializer, responses={202: ProjectSerializer})
    def post(self, request):
        serializer = GitImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        project = create_pending_git_project(
            request.user,
            url=serializer.validated_data["url"],
            name=serializer.validated_data.get("name", ""),
            description=serializer.validated_data.get("description", ""),
        )
        try:
            import_git_project.delay(str(project.id))
        except Exception:
            logger.error(
                "Impossible de mettre en file l'import Git",
                extra={"project_id": str(project.id)},
            )
            Project.objects.filter(id=project.id).update(
                import_status=Project.ImportStatus.FAILED,
                import_error="Le service d'import est momentanément indisponible.",
            )
            return Response(
                error_body(
                    "import_unavailable",
                    "Le service d'import est momentanément indisponible.",
                    request_id=getattr(request, "request_id", "-"),
                ),
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        project.refresh_from_db()
        return Response(ProjectSerializer(project).data, status=status.HTTP_202_ACCEPTED)
