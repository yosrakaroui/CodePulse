from __future__ import annotations

import logging

from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from analysis.api.serializers import (
    AnalysisCapabilitiesSerializer,
    AnalysisRunCreateSerializer,
    AnalysisRunSerializer,
)
from analysis.models import AnalysisRun
from analysis.selectors.runs import runs_for_project
from analysis.services.capabilities import capabilities_payload
from analysis.services.exceptions import AnalysisInProgress, AnalysisRejected
from analysis.services.runs import create_analysis_run, mark_queue_failure
from analysis.tasks import run_project_analysis
from common.api.exceptions import error_body
from projects.selectors.projects import get_project_for_user

logger = logging.getLogger("codepulse.analysis")


def _error_response(request, code: str, message: str, *, details=None, http_status: int):
    return Response(
        error_body(
            code,
            message,
            details=details,
            request_id=getattr(request, "request_id", "-"),
        ),
        status=http_status,
    )


class ProjectAnalysisListCreateView(generics.ListCreateAPIView):
    serializer_class = AnalysisRunSerializer
    permission_classes = [IsAuthenticated]
    throttle_scope = "analysis_run"

    def get_throttles(self):
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    def get_queryset(self):
        project = get_project_for_user(self.request.user, self.kwargs["project_id"])
        status_value = self.request.query_params.get("status")
        if status_value and status_value not in AnalysisRun.Status.values:
            raise DRFValidationError({"status": ["Valeur de statut invalide."]})
        return runs_for_project(project, status=status_value)

    @extend_schema(request=AnalysisRunCreateSerializer, responses={202: AnalysisRunSerializer})
    def create(self, request, *args, **kwargs):
        project = get_project_for_user(request.user, self.kwargs["project_id"])
        payload = AnalysisRunCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)
        try:
            run = create_analysis_run(
                project,
                request.user,
                analyzers=payload.validated_data.get("analyzers"),
            )
        except AnalysisInProgress as exc:
            return _error_response(
                request,
                "analysis_in_progress",
                "Une analyse est déjà en cours pour ce projet.",
                details={"analysis_run_id": str(exc.run_id)},
                http_status=status.HTTP_409_CONFLICT,
            )
        except AnalysisRejected as exc:
            return _error_response(
                request,
                exc.code,
                str(exc),
                details={"project_id": str(project.id)},
                http_status=status.HTTP_409_CONFLICT,
            )

        try:
            run_project_analysis.delay(str(run.id))
        except Exception:
            logger.error(
                "Impossible de mettre en file l'analyse",
                extra={"analysis_run_id": str(run.id), "project_id": str(project.id)},
            )
            mark_queue_failure(run)
            return _error_response(
                request,
                "analysis_unavailable",
                "Le service d'analyse est momentanément indisponible.",
                details={"analysis_run_id": str(run.id)},
                http_status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(AnalysisRunSerializer(run).data, status=status.HTTP_202_ACCEPTED)


class AnalysisRunDetailView(generics.RetrieveAPIView):
    serializer_class = AnalysisRunSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return AnalysisRun.objects.filter(project__owner=self.request.user)


class AnalysisCapabilitiesView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: AnalysisCapabilitiesSerializer})
    def get(self, request):
        return Response(capabilities_payload())
