from django.urls import path

from assistant.api.views import (
    AssistantHistoryView,
    AssistantStatusView,
    ExplainFindingView,
    ExplainSnippetView,
    FixFindingView,
    ProjectQuestionView,
)

urlpatterns = [
    path("assistant/status/", AssistantStatusView.as_view(), name="assistant-status"),
    path(
        "projects/<uuid:project_id>/assistant/messages/",
        AssistantHistoryView.as_view(),
        name="assistant-messages",
    ),
    path(
        "projects/<uuid:project_id>/assistant/findings/<uuid:finding_id>/explain/",
        ExplainFindingView.as_view(),
        name="assistant-finding-explain",
    ),
    path(
        "projects/<uuid:project_id>/assistant/findings/<uuid:finding_id>/fix/",
        FixFindingView.as_view(),
        name="assistant-finding-fix",
    ),
    path(
        "projects/<uuid:project_id>/assistant/snippet/",
        ExplainSnippetView.as_view(),
        name="assistant-snippet-explain",
    ),
    path(
        "projects/<uuid:project_id>/assistant/ask/",
        ProjectQuestionView.as_view(),
        name="assistant-project-question",
    ),
]
