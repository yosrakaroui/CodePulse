from __future__ import annotations

from drf_spectacular.utils import extend_schema
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from assistant.api.serializers import (
    AIMessageSerializer,
    AssistantHistorySerializer,
    AssistantStatusSerializer,
    FindingActionRequestSerializer,
    ProjectQuestionRequestSerializer,
    SnippetRequestSerializer,
)
from assistant.services.assistant import (
    AssistantError,
    ask_project,
    assistant_status_payload,
    explain_finding,
    explain_snippet,
    history_limit,
    list_messages,
)
from common.api.exceptions import error_body
from projects.selectors.projects import get_project_for_user


def _private_response(data, *, status: int = 200) -> Response:
    response = Response(data, status=status)
    response["Cache-Control"] = "private, no-store"
    return response


def _error_response(request, exc: AssistantError) -> Response:
    return Response(
        error_body(
            exc.code,
            exc.message,
            details=exc.details,
            request_id=getattr(request, "request_id", "-"),
        ),
        status=exc.http_status,
        headers={"Cache-Control": "private, no-store"},
    )


class AssistantStatusView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="assistant_status_retrieve",
        responses={200: AssistantStatusSerializer},
        description="État réel de l'assistant IA (aucun appel au fournisseur).",
    )
    def get(self, request):
        return _private_response(assistant_status_payload())


class _ProjectAssistantView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "assistant"

    def _project(self, request):
        return get_project_for_user(request.user, self.kwargs["project_id"])

    def _respond(self, request, handler) -> Response:
        project = self._project(request)
        try:
            message = handler(project)
        except AssistantError as exc:
            return _error_response(request, exc)
        return _private_response(AIMessageSerializer(message).data, status=201)


class ExplainFindingView(_ProjectAssistantView):
    @extend_schema(
        operation_id="assistant_finding_explain_create",
        request=FindingActionRequestSerializer,
        responses={201: AIMessageSerializer},
        description="Explique un finding du projet à partir d'un extrait borné et masqué.",
    )
    def post(self, request, project_id, finding_id):
        serializer = FindingActionRequestSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        return self._respond(
            request,
            lambda project: explain_finding(
                request.user,
                project,
                finding_id,
                focus=serializer.validated_data.get("question", ""),
            ),
        )


class FixFindingView(_ProjectAssistantView):
    @extend_schema(
        operation_id="assistant_finding_fix_create",
        request=FindingActionRequestSerializer,
        responses={201: AIMessageSerializer},
        description="Propose une correction pour un finding, sans exécuter de code.",
    )
    def post(self, request, project_id, finding_id):
        serializer = FindingActionRequestSerializer(data=request.data or {})
        serializer.is_valid(raise_exception=True)
        return self._respond(
            request,
            lambda project: explain_finding(
                request.user,
                project,
                finding_id,
                propose_fix=True,
                focus=serializer.validated_data.get("question", ""),
            ),
        )


class ExplainSnippetView(_ProjectAssistantView):
    @extend_schema(
        operation_id="assistant_snippet_explain_create",
        request=SnippetRequestSerializer,
        responses={201: AIMessageSerializer},
        description="Explique un extrait de fichier borné et masqué du projet.",
    )
    def post(self, request, project_id):
        serializer = SnippetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return self._respond(
            request,
            lambda project: explain_snippet(
                request.user,
                project,
                file_path=data["file_path"],
                line_start=data.get("line_start"),
                line_end=data.get("line_end"),
                focus=data.get("question", ""),
            ),
        )


class ProjectQuestionView(_ProjectAssistantView):
    @extend_schema(
        operation_id="assistant_project_question_create",
        request=ProjectQuestionRequestSerializer,
        responses={201: AIMessageSerializer},
        description="Répond à une question limitée au contexte du projet.",
    )
    def post(self, request, project_id):
        serializer = ProjectQuestionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        return self._respond(
            request,
            lambda project: ask_project(
                request.user,
                project,
                question=serializer.validated_data["question"],
            ),
        )


class AssistantHistoryView(_ProjectAssistantView):
    @extend_schema(
        operation_id="assistant_messages_list",
        responses={200: AssistantHistorySerializer},
        description="Historique borné des réponses d'assistant du propriétaire.",
    )
    def get(self, request, project_id):
        project = self._project(request)
        raw_limit = request.query_params.get("limit")
        try:
            requested_limit = int(raw_limit) if raw_limit is not None else None
        except ValueError:
            requested_limit = None
        messages = list(list_messages(request.user, project, limit=requested_limit))
        payload = {
            "count": len(messages),
            "limit": history_limit(),
            "results": AIMessageSerializer(messages, many=True).data,
        }
        return _private_response(payload)
