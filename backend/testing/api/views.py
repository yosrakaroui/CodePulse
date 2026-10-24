from __future__ import annotations

import logging

from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.exceptions import ValidationError as DRFValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from common.api.exceptions import error_body
from projects.selectors.projects import get_project_for_user
from testing.api.serializers import (
    TestCapabilitiesSerializer,
    TestRunCreateSerializer,
    TestRunDetailSerializer,
    TestRunListSerializer,
)
from testing.models import TestRun
from testing.selectors.runs import get_run_for_user, runs_for_project
from testing.services.capabilities import capabilities_payload
from testing.services.exceptions import (
    SandboxUnavailable,
    TestRejected,
    TestRunInProgress,
)
from testing.services.execution import create_test_run, mark_queue_failure
from testing.tasks import run_project_tests

logger = logging.getLogger("codepulse.testing")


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


class ProjectTestRunListCreateView(generics.ListCreateAPIView):
    serializer_class = TestRunListSerializer
    permission_classes = [IsAuthenticated]
    throttle_scope = "test_run"

    def get_throttles(self):
        if self.request.method == "POST":
            return [ScopedRateThrottle()]
        return []

    def get_queryset(self):
        project = get_project_for_user(self.request.user, self.kwargs["project_id"])
        status_value = self.request.query_params.get("status")
        if status_value and status_value not in TestRun.Status.values:
            raise DRFValidationError({"status": ["Valeur de statut invalide."]})
        return runs_for_project(project, status=status_value)

    @extend_schema(
        request=TestRunCreateSerializer,
        responses={202: TestRunDetailSerializer},
    )
    def create(self, request, *args, **kwargs):
        project = get_project_for_user(request.user, self.kwargs["project_id"])
        payload = TestRunCreateSerializer(data=request.data)
        payload.is_valid(raise_exception=True)

        try:
            run = create_test_run(
                project,
                request.user,
                framework=payload.validated_data.get("framework"),
            )
        except TestRunInProgress as exc:
            return _error_response(
                request,
                "test_run_in_progress",
                "Une exécution de tests est déjà en cours pour ce projet.",
                details={"test_run_id": str(exc.run_id)},
                http_status=status.HTTP_409_CONFLICT,
            )
        except SandboxUnavailable as exc:
            return _error_response(
                request,
                exc.code,
                str(exc),
                details={"project_id": str(project.id)},
                http_status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )
        except TestRejected as exc:
            return _error_response(
                request,
                exc.code,
                str(exc),
                details={"project_id": str(project.id)},
                http_status=status.HTTP_409_CONFLICT,
            )

        try:
            run_project_tests.delay(str(run.id))
        except Exception:
            logger.error(
                "Impossible de mettre en file l'exécution des tests",
                extra={"test_run_id": str(run.id), "project_id": str(project.id)},
            )
            mark_queue_failure(run)
            return _error_response(
                request,
                "test_service_unavailable",
                "Le service d'exécution des tests est momentanément indisponible.",
                details={"test_run_id": str(run.id)},
                http_status=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        return Response(
            TestRunDetailSerializer(run).data,
            status=status.HTTP_202_ACCEPTED,
        )


class TestRunDetailView(generics.RetrieveAPIView):
    serializer_class = TestRunDetailSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return TestRun.objects.filter(project__owner=self.request.user)

    def get_object(self):
        return get_run_for_user(self.request.user, self.kwargs["pk"])


class TestCapabilitiesView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: TestCapabilitiesSerializer})
    def get(self, request):
        return Response(capabilities_payload())
