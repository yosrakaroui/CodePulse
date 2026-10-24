from django.urls import path

from analysis.api.views import (
    AnalysisCapabilitiesView,
    AnalysisRunDetailView,
    ProjectAnalysisListCreateView,
)

urlpatterns = [
    path(
        "projects/<uuid:project_id>/analyses/",
        ProjectAnalysisListCreateView.as_view(),
        name="project-analysis-list",
    ),
    path("analyses/<uuid:pk>/", AnalysisRunDetailView.as_view(), name="analysis-detail"),
    path(
        "analysis/capabilities/",
        AnalysisCapabilitiesView.as_view(),
        name="analysis-capabilities",
    ),
]
