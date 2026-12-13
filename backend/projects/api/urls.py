from django.urls import path

from projects.api.views import (
    GitHubDisconnectView,
    GitHubImportView,
    GitHubPrivateAccessView,
    GitHubReimportView,
    GitHubRepositoriesView,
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
    path("import/github/", GitHubImportView.as_view(), name="project-import-github"),
    path(
        "github/repositories/", GitHubRepositoriesView.as_view(), name="project-github-repositories"
    ),
    path(
        "github/private-access/",
        GitHubPrivateAccessView.as_view(),
        name="project-github-private-access",
    ),
    path("github/disconnect/", GitHubDisconnectView.as_view(), name="project-github-disconnect"),
    path(
        "<uuid:pk>/reimport/github/", GitHubReimportView.as_view(), name="project-github-reimport"
    ),
    path("<uuid:pk>/", ProjectDetailView.as_view(), name="project-detail"),
    path("<uuid:pk>/files/", ProjectFileListView.as_view(), name="project-files"),
    path(
        "<uuid:pk>/files/<int:file_id>/",
        ProjectFileDetailView.as_view(),
        name="project-file-detail",
    ),
]
