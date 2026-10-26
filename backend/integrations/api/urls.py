from django.urls import path

from integrations.api.views import (
    GitLabStatusView,
    ProjectDeploymentListView,
    ProjectEnvironmentListView,
    ProjectPipelineDetailView,
    ProjectPipelineListView,
)

urlpatterns = [
    path(
        "integrations/gitlab/status/",
        GitLabStatusView.as_view(),
        name="gitlab-status",
    ),
    path(
        "projects/<uuid:project_id>/gitlab/pipelines/",
        ProjectPipelineListView.as_view(),
        name="project-gitlab-pipelines",
    ),
    path(
        "projects/<uuid:project_id>/gitlab/pipelines/<int:pipeline_id>/",
        ProjectPipelineDetailView.as_view(),
        name="project-gitlab-pipeline-detail",
    ),
    path(
        "projects/<uuid:project_id>/gitlab/environments/",
        ProjectEnvironmentListView.as_view(),
        name="project-gitlab-environments",
    ),
    path(
        "projects/<uuid:project_id>/gitlab/deployments/",
        ProjectDeploymentListView.as_view(),
        name="project-gitlab-deployments",
    ),
]
