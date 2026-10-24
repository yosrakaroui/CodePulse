from django.urls import path

from dashboard.api.views import (
    DashboardHistoryView,
    DashboardOverviewView,
    ProjectDashboardView,
)

urlpatterns = [
    path("dashboard/", DashboardOverviewView.as_view(), name="dashboard-overview"),
    path("dashboard/history/", DashboardHistoryView.as_view(), name="dashboard-history"),
    path(
        "projects/<uuid:project_id>/dashboard/",
        ProjectDashboardView.as_view(),
        name="project-dashboard",
    ),
]
