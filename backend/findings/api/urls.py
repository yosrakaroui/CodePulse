from django.urls import path

from findings.api.views import FindingDetailView, FindingFavoriteView, ProjectFindingListView

urlpatterns = [
    path(
        "projects/<uuid:project_id>/findings/",
        ProjectFindingListView.as_view(),
        name="project-findings",
    ),
    path("findings/<uuid:pk>/", FindingDetailView.as_view(), name="finding-detail"),
    path(
        "findings/<uuid:pk>/favorite/",
        FindingFavoriteView.as_view(),
        name="finding-favorite",
    ),
]
