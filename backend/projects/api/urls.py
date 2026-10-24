from django.urls import path

from projects.api.views import (
    GitImportView,
    ProjectDetailView,
    ProjectFileDetailView,
    ProjectFileListView,
    ProjectListCreateView,
    ZipImportView,
)

urlpatterns = [
    path("", ProjectListCreateView.as_view(), name="project-list"),
    path("import/zip/", ZipImportView.as_view(), name="project-import-zip"),
    path("import/git/", GitImportView.as_view(), name="project-import-git"),
    path("<uuid:pk>/", ProjectDetailView.as_view(), name="project-detail"),
    path("<uuid:pk>/files/", ProjectFileListView.as_view(), name="project-files"),
    path(
        "<uuid:pk>/files/<int:file_id>/",
        ProjectFileDetailView.as_view(),
        name="project-file-detail",
    ),
]
