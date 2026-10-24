from django.urls import path

from reports.api.views import ReportHtmlView, ReportJsonView, ReportPdfView

urlpatterns = [
    path(
        "analyses/<uuid:pk>/report/",
        ReportJsonView.as_view(),
        name="analysis-report",
    ),
    path(
        "analyses/<uuid:pk>/report.html",
        ReportHtmlView.as_view(),
        name="analysis-report-html",
    ),
    path(
        "analyses/<uuid:pk>/report.pdf",
        ReportPdfView.as_view(),
        name="analysis-report-pdf",
    ),
]
