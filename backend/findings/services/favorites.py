from __future__ import annotations

from findings.models import Finding, FindingFavorite


def add_favorite(user, finding: Finding) -> bool:
    _favorite, created = FindingFavorite.objects.get_or_create(
        user=user,
        finding=finding,
    )
    return created


def remove_favorite(user, finding: Finding) -> bool:
    deleted, _details = FindingFavorite.objects.filter(user=user, finding=finding).delete()
    return deleted > 0
