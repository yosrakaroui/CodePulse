from __future__ import annotations

from assistant.models import AIMessage


def messages_for_project(user, project, limit: int):
    return AIMessage.objects.filter(user=user, project=project)[:limit]
