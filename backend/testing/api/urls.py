from django.urls import path

from testing.api.views import (
    ProjectTestRunListCreateView,
    TestCapabilitiesView,
    TestRunDetailView,
)

urlpatterns = [
    path(
        "projects/<uuid:project_id>/test-runs/",
        ProjectTestRunListCreateView.as_view(),
        name="project-test-run-list",
    ),
    path("test-runs/<uuid:pk>/", TestRunDetailView.as_view(), name="test-run-detail"),
    path(
        "testing/capabilities/",
        TestCapabilitiesView.as_view(),
        name="testing-capabilities",
    ),
]
