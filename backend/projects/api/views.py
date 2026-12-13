import logging

from django.conf import settings
from django.db import transaction
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from accounts.services.oauth import (
    OAuthFailure,
    begin_oauth,
    clear_github_token,
    decrypt_github_token,
    get_github_identity,
    has_github_identity,
)
from common.api.exceptions import error_body
from projects.api.serializers import (
    GitHubImportSerializer,
    GitImportSerializer,
    ProjectFileContentSerializer,
    ProjectFileSerializer,
    ProjectSerializer,
    ZipImportSerializer,
)
from projects.models import Project, ProjectFile
from projects.selectors.projects import (
    files_for_project,
    get_file_for_project,
    get_project_for_user,
    projects_for_user,
)
from projects.services.exceptions import ImportRejected
from projects.services.github_import import (
    collect_github_files,
    import_github_project,
    parse_github_url,
)
from projects.services.project_service import create_pending_git_project, imported_files_to_rows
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


class GitHubImportView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "project_import"

    def post(self, request):
        serializer = GitHubImportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        parse_github_url(serializer.validated_data["url"])
        identity = get_github_identity(request.user)
        try:
            token = (
                decrypt_github_token(identity)
                if identity and identity.encrypted_access_token
                else ""
            )
            project = import_github_project(
                owner_user=request.user,
                url=serializer.validated_data["url"],
                ref=serializer.validated_data.get("ref", ""),
                name=serializer.validated_data.get("name", ""),
                description=serializer.validated_data.get("description", ""),
                token=token,
            )
        except Exception as exc:
            if isinstance(exc, ImportRejected):
                raise DRFValidationError({"url": [str(exc)]}) from exc
            logger.warning(
                "GitHub private access unavailable", extra={"user_id": str(request.user.id)}
            )
            return Response(
                error_body(
                    "github_authorization_unavailable",
                    "Reconnectez l'accès aux dépôts privés GitHub.",
                    request_id=getattr(request, "request_id", "-"),
                ),
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(ProjectSerializer(project).data, status=status.HTTP_201_CREATED)


class GitHubRepositoriesView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "github_repo_list"

    def get(self, request):
        import requests

        identity = get_github_identity(request.user)
        if not identity:
            return Response(
                {
                    "connected": False,
                    "private_access": False,
                    "private_access_configured": bool(settings.GITHUB_TOKEN_ENCRYPTION_KEY),
                    "repositories": [],
                }
            )
        try:
            token = decrypt_github_token(identity) if identity.encrypted_access_token else ""
        except Exception:
            return Response(
                {"message": "Reconnectez l'accès aux dépôts privés GitHub."}, status=503
            )
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "CodePulseAI",
        }
        endpoint = (
            "https://api.github.com/user/repos?visibility=all&affiliation=owner,collaborator,organization_member&sort=updated&per_page=100"
            if token
            else f"https://api.github.com/users/{identity.provider_login}/repos?type=owner&sort=updated&per_page=100"
        )
        if token:
            headers["Authorization"] = f"Bearer {token}"
        try:
            response = requests.get(
                endpoint,
                headers=headers,
                timeout=settings.OAUTH_HTTP_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
        except requests.RequestException:
            return Response({"message": "GitHub est temporairement injoignable."}, status=503)
        if response.status_code != 200:
            return Response({"message": "Impossible de charger les dépôts GitHub."}, status=502)
        repos = [
            {
                "full_name": item["full_name"],
                "html_url": item["html_url"],
                "private": item["private"],
                "default_branch": item["default_branch"],
                "description": item.get("description") or "",
            }
            for item in response.json()[:100]
            if isinstance(item, dict) and item.get("full_name") and item.get("html_url")
        ]
        return Response(
            {
                "connected": True,
                "private_access": bool(token),
                "private_access_configured": bool(settings.GITHUB_TOKEN_ENCRYPTION_KEY),
                "repositories": repos,
            }
        )


class GitHubPrivateAccessView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "oauth"

    def post(self, request):
        if not settings.GITHUB_TOKEN_ENCRYPTION_KEY:
            return Response(
                {"message": "Le stockage sécurisé des accès privés GitHub n'est pas configuré."},
                status=503,
            )
        if not has_github_identity(request.user):
            return Response({"message": "Connectez-vous d'abord avec GitHub."}, status=400)
        try:
            url = begin_oauth("github", intent="private", user=request.user)
            from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

            pieces = urlsplit(url)
            query = dict(parse_qsl(pieces.query))
            response = Response(
                {
                    "url": urlunsplit(
                        (
                            pieces.scheme,
                            pieces.netloc,
                            pieces.path,
                            urlencode(query),
                            pieces.fragment,
                        )
                    )
                }
            )
            response.set_cookie(
                "oauth_state_github",
                query["state"],
                max_age=600,
                httponly=True,
                secure=settings.OAUTH_COOKIE_SECURE,
                samesite="Lax",
                path="/api/auth/github/callback/",
            )
            return response
        except OAuthFailure as exc:
            return Response({"message": str(exc)}, status=503)


class GitHubDisconnectView(APIView):
    permission_classes = [IsAuthenticated]

    def delete(self, request):
        identity = get_github_identity(request.user)
        if identity:
            if (
                identity.encrypted_access_token
                and settings.GITHUB_OAUTH_CLIENT_ID
                and settings.GITHUB_OAUTH_CLIENT_SECRET
            ):
                try:
                    import requests

                    requests.delete(
                        f"https://api.github.com/applications/{settings.GITHUB_OAUTH_CLIENT_ID}/token",
                        auth=(settings.GITHUB_OAUTH_CLIENT_ID, settings.GITHUB_OAUTH_CLIENT_SECRET),
                        json={"access_token": decrypt_github_token(identity)},
                        headers={
                            "Accept": "application/vnd.github+json",
                            "X-GitHub-Api-Version": "2022-11-28",
                        },
                        timeout=settings.OAUTH_HTTP_TIMEOUT_SECONDS,
                        allow_redirects=False,
                    )
                except Exception:
                    logger.warning(
                        "La révocation distante GitHub a échoué",
                        extra={"user_id": str(request.user.id)},
                    )
            clear_github_token(identity)
        return Response(status=204)


class GitHubReimportView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "project_import"

    def post(self, request, pk):
        project = get_project_for_user(request.user, pk)
        if project.source_type != Project.SourceType.GITHUB:
            raise DRFValidationError({"project": ["Ce projet ne vient pas de GitHub."]})
        ref = request.data.get("ref", project.source_ref)
        identity = get_github_identity(request.user)
        try:
            token = (
                decrypt_github_token(identity)
                if identity and identity.encrypted_access_token
                else ""
            )
            repo_owner, repo, _canonical, branch, files, skipped = collect_github_files(
                project.source_url, ref, token
            )
            with transaction.atomic():
                ProjectFile.objects.filter(project=project).delete()
                ProjectFile.objects.bulk_create(
                    imported_files_to_rows(project, files), batch_size=200
                )
                project.source_ref = branch
                project.source_repository = f"{repo_owner}/{repo}"
                project.files_count = len(files)
                project.skipped_files_count = skipped
                project.import_status = Project.ImportStatus.COMPLETED
                project.import_error = ""
                project.save(
                    update_fields=[
                        "source_ref",
                        "source_repository",
                        "files_count",
                        "skipped_files_count",
                        "import_status",
                        "import_error",
                        "updated_at",
                    ]
                )
        except Exception as exc:
            if isinstance(exc, ImportRejected):
                raise DRFValidationError({"project": [str(exc)]}) from exc
            logger.warning(
                "GitHub private access unavailable", extra={"user_id": str(request.user.id)}
            )
            return Response(
                error_body(
                    "github_authorization_unavailable",
                    "Reconnectez l'accès aux dépôts privés GitHub.",
                    request_id=getattr(request, "request_id", "-"),
                ),
                status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        return Response(ProjectSerializer(project).data)
