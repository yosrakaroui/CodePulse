from django.conf import settings
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from common.api.serializers import HealthLiveSerializer, HealthReadySerializer
from common.services import health


class HealthLiveView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    pagination_class = None

    @extend_schema(responses={200: HealthLiveSerializer}, auth=[])
    def get(self, request):
        return Response({"status": "ok", "version": settings.APP_VERSION})


class HealthReadyView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    pagination_class = None

    @extend_schema(
        responses={200: HealthReadySerializer, 503: HealthReadySerializer},
        auth=[],
    )
    def get(self, request):
        payload = health.readiness()
        http_status = (
            status.HTTP_200_OK if payload["status"] == "ok" else status.HTTP_503_SERVICE_UNAVAILABLE
        )
        return Response(payload, status=http_status)
