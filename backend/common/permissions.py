from rest_framework.permissions import BasePermission


class IsObjectOwner(BasePermission):
    message = "Vous n'avez pas accès à cette ressource."

    def has_object_permission(self, request, view, obj) -> bool:
        owner_id = getattr(obj, "owner_id", None)
        if owner_id is None:
            owner_id = getattr(obj, "requested_by_id", None)
        return bool(request.user and request.user.is_authenticated and owner_id == request.user.id)
