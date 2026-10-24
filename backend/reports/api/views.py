from __future__ import annotations

import logging

from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from common.api.exceptions import error_body
from reports.api.serializers import ReportErrorSerializer, ReportSerializer
from reports.selectors.reports import get_report_run
from reports.services.builder import build_report
from reports.services.renderers import render_html, render_pdf, report_filename

logger = logging.getLogger("codepulse.reports")

REPORTABLE_STATUS = "completed"
HTML_CSP = (
    "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; "
    "form-action 'none'; frame-ancestors 'none'"
)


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


def _private_headers(response, *, content_disposition: str, html: bool = False):
    response["Cache-Control"] = "private, no-store, max-age=0"
    response["Pragma"] = "no-cache"
    response["Expires"] = "0"
    response["Content-Disposition"] = content_disposition
    response["X-Content-Type-Options"] = "nosniff"
    response["Referrer-Policy"] = "no-referrer"
    response["X-Robots-Tag"] = "noindex, nofollow, noarchive"
    response["Vary"] = "Authorization"
    if html:
        response["Content-Security-Policy"] = HTML_CSP
        response["Content-Language"] = "fr"
    return response


class ReportBaseView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "report_download"

    def get_throttles(self):
        return [ScopedRateThrottle()]

    def _payload(self, request, pk):
        run = get_report_run(request.user, pk)
        if run.status != REPORTABLE_STATUS:
            return None, _error_response(
                request,
                "report_not_ready",
                "Le rapport n'est disponible que pour une analyse terminée.",
                details={"analysis_run_id": str(run.id), "status": run.status},
                http_status=status.HTTP_409_CONFLICT,
            )
        try:
            return build_report(run), None
        except Exception:
            logger.exception(
                "Échec de la construction du rapport",
                extra={"analysis_run_id": str(run.id)},
            )
            return None, _error_response(
                request,
                "report_generation_failed",
                "Le rapport n'a pas pu être généré.",
                details={"analysis_run_id": str(run.id)},
                http_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )

    def _rendered(self, request, payload, renderer):
        try:
            return renderer(payload), None
        except Exception:
            logger.exception(
                "Échec du rendu du rapport",
                extra={"analysis_run_id": str(payload["analysis"]["id"])},
            )
            return None, _error_response(
                request,
                "report_generation_failed",
                "Le rapport n'a pas pu être généré.",
                details={"analysis_run_id": str(payload["analysis"]["id"])},
                http_status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )


class ReportJsonView(ReportBaseView):
    @extend_schema(
        summary="Rapport d'analyse au format JSON",
        responses={
            200: ReportSerializer,
            409: ReportErrorSerializer,
            500: ReportErrorSerializer,
        },
    )
    def get(self, request, pk):
        payload, error = self._payload(request, pk)
        if error is not None:
            return error
        response = Response(payload)
        return _private_headers(
            response,
            content_disposition=f'inline; filename="{report_filename(payload, "json")}"',
        )


class ReportHtmlView(ReportBaseView):
    @extend_schema(
        summary="Rapport d'analyse au format HTML",
        responses={
            (200, "text/html"): OpenApiResponse(
                response=OpenApiTypes.STR,
                description="Rapport HTML autonome, sans ressource externe.",
            ),
            409: ReportErrorSerializer,
            500: ReportErrorSerializer,
        },
    )
    def get(self, request, pk):
        payload, error = self._payload(request, pk)
        if error is not None:
            return error
        html, error = self._rendered(request, payload, render_html)
        if error is not None:
            return error
        response = HttpResponse(html, content_type="text/html; charset=utf-8")
        return _private_headers(
            response,
            content_disposition=f'inline; filename="{report_filename(payload, "html")}"',
            html=True,
        )


class ReportPdfView(ReportBaseView):
    @extend_schema(
        summary="Rapport d'analyse au format PDF",
        responses={
            (200, "application/pdf"): OpenApiResponse(
                response=OpenApiTypes.BINARY,
                description="Rapport PDF généré localement, sans service externe.",
            ),
            409: ReportErrorSerializer,
            500: ReportErrorSerializer,
        },
    )
    def get(self, request, pk):
        payload, error = self._payload(request, pk)
        if error is not None:
            return error
        pdf, error = self._rendered(request, payload, render_pdf)
        if error is not None:
            return error
        response = HttpResponse(pdf, content_type="application/pdf")
        return _private_headers(
            response,
            content_disposition=(f'attachment; filename="{report_filename(payload, "pdf")}"'),
        )
