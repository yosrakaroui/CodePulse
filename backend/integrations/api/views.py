from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from common.api.exceptions import error_body
from integrations.api.serializers import (
    DeploymentListResponseSerializer,
    EnvironmentListResponseSerializer,
    GitLabStatusSerializer,
    PipelineDetailResponseSerializer,
    PipelineListResponseSerializer,
)
from integrations.services.gitlab import (
    GitLabError,
    get_pipeline,
    gitlab_status_payload,
    list_deployments,
    list_environments,
    list_pipelines,
)
from projects.selectors.projects import get_project_for_user


def _error_response(request, exc: GitLabError):
    return Response(
        error_body(
            exc.code,
            exc.message,
            details=exc.details,
            request_id=getattr(request, "request_id", "-"),
        ),
        status=exc.http_status,
    )


class GitLabStatusView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        responses={200: GitLabStatusSerializer},
        description="État réel de l'intégration GitLab (aucun appel réseau).",
    )
    def get(self, request):
        return Response(gitlab_status_payload())


class _ProjectGitLabView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "gitlab_read"

    def _project(self, request):
        return get_project_for_user(request.user, self.kwargs["project_id"])

    def _respond(self, request, handler, serializer_class, *args):
        project = self._project(request)
        try:
            payload = handler(project, *args)
        except GitLabError as exc:
            return _error_response(request, exc)
        return Response(serializer_class(payload).data)


class ProjectPipelineListView(_ProjectGitLabView):
    @extend_schema(
        operation_id="gitlab_pipelines_list",
        responses={200: PipelineListResponseSerializer},
        description="Derniers pipelines GitLab du projet, en lecture seule.",
    )
    def get(self, request, project_id):
        return self._respond(request, list_pipelines, PipelineListResponseSerializer)


class ProjectPipelineDetailView(_ProjectGitLabView):
    @extend_schema(
        operation_id="gitlab_pipeline_retrieve",
        responses={200: PipelineDetailResponseSerializer},
        description="Détail d'un pipeline GitLab et de ses jobs, en lecture seule.",
    )
    def get(self, request, project_id, pipeline_id):
        return self._respond(
            request,
            get_pipeline,
            PipelineDetailResponseSerializer,
            pipeline_id,
        )


class ProjectEnvironmentListView(_ProjectGitLabView):
    @extend_schema(
        operation_id="gitlab_environments_list",
        responses={200: EnvironmentListResponseSerializer},
        description="Environnements GitLab du projet, en lecture seule.",
    )
    def get(self, request, project_id):
        return self._respond(request, list_environments, EnvironmentListResponseSerializer)


class ProjectDeploymentListView(_ProjectGitLabView):
    @extend_schema(
        operation_id="gitlab_deployments_list",
        responses={200: DeploymentListResponseSerializer},
        description="Déploiements GitLab enregistrés pour le projet, en lecture seule.",
    )
    def get(self, request, project_id):
        return self._respond(request, list_deployments, DeploymentListResponseSerializer)
