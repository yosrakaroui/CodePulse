from types import SimpleNamespace

from common.permissions import IsObjectOwner


def test_owner_is_allowed():
    request = SimpleNamespace(user=SimpleNamespace(id="user-1", is_authenticated=True))
    obj = SimpleNamespace(owner_id="user-1")

    assert IsObjectOwner().has_object_permission(request, None, obj) is True


def test_other_user_is_denied_even_if_staff():
    request = SimpleNamespace(
        user=SimpleNamespace(id="user-2", is_authenticated=True, is_staff=True)
    )
    obj = SimpleNamespace(owner_id="user-1")

    assert IsObjectOwner().has_object_permission(request, None, obj) is False


def test_object_without_owner_is_denied():
    request = SimpleNamespace(user=SimpleNamespace(id="user-1", is_authenticated=True))

    assert IsObjectOwner().has_object_permission(request, None, object()) is False
