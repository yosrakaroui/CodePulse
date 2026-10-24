import pytest
from rest_framework_simplejwt.tokens import RefreshToken

from accounts.models import User

TEST_PASSWORD = "Correct-Horse-Battery-9"


def _login(client, email="alice@example.com", password=TEST_PASSWORD):
    return client.post(
        "/api/auth/login/",
        {"email": email, "password": password},
        format="json",
    )


@pytest.mark.django_db
def test_register_creates_user_and_returns_no_secret(api_client):
    response = api_client.post(
        "/api/auth/register/",
        {
            "email": "New.User@Example.com",
            "password": TEST_PASSWORD,
            "display_name": "Nouvel utilisateur",
        },
        format="json",
    )

    assert response.status_code == 201
    body = response.json()
    assert body["email"] == "new.user@example.com"
    assert body["display_name"] == "Nouvel utilisateur"
    assert "password" not in body
    user = User.objects.get(email="new.user@example.com")
    assert user.check_password(TEST_PASSWORD)
    assert user.password.startswith("md5$")  # test settings seulement, prod = Argon2


@pytest.mark.django_db
def test_register_rejects_duplicate_email_case_insensitive(api_client, user):
    response = api_client.post(
        "/api/auth/register/",
        {"email": "ALICE@example.com", "password": TEST_PASSWORD},
        format="json",
    )

    assert response.status_code == 400
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert "email" in error["details"]
    assert User.objects.filter(email__iexact="alice@example.com").count() == 1


@pytest.mark.django_db
def test_register_rejects_weak_password(api_client):
    response = api_client.post(
        "/api/auth/register/",
        {"email": "weak@example.com", "password": "password123"},
        format="json",
    )

    assert response.status_code == 400
    assert "password" in response.json()["error"]["details"]
    assert not User.objects.filter(email="weak@example.com").exists()


@pytest.mark.django_db
def test_login_returns_tokens_and_user(api_client, user):
    response = _login(api_client)

    assert response.status_code == 200
    body = response.json()
    assert body["access"]
    assert body["refresh"]
    assert body["user"]["email"] == user.email
    assert "password" not in response.content.decode()


@pytest.mark.django_db
def test_login_rejects_bad_credentials_with_uniform_error(api_client, user):
    response = _login(api_client, password="Wrong-Password-123")

    assert response.status_code == 401
    error = response.json()["error"]
    assert error["code"] == "authentication_failed"
    assert "password" not in error["message"].lower()


@pytest.mark.django_db
def test_access_token_authenticates_profile(api_client, user):
    login = _login(api_client)
    access = login.json()["access"]

    response = api_client.get("/api/auth/me/", HTTP_AUTHORIZATION=f"Bearer {access}")

    assert response.status_code == 200
    assert response.json()["email"] == user.email


@pytest.mark.django_db
def test_profile_requires_authentication(api_client):
    response = api_client.get("/api/auth/me/")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "authentication_required"


@pytest.mark.django_db
def test_profile_update_is_limited_to_display_name(api_client, user):
    login = _login(api_client)
    access = login.json()["access"]

    response = api_client.patch(
        "/api/auth/me/",
        {"display_name": "Alice Modifiée", "email": "attacker@example.com"},
        HTTP_AUTHORIZATION=f"Bearer {access}",
        format="json",
    )

    assert response.status_code == 200
    assert response.json()["display_name"] == "Alice Modifiée"
    user.refresh_from_db()
    assert user.email == "alice@example.com"


@pytest.mark.django_db
def test_refresh_rotates_and_blacklists_old_token(api_client, user):
    tokens = _login(api_client).json()

    rotated = api_client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")

    assert rotated.status_code == 200
    assert rotated.json()["refresh"] != tokens["refresh"]

    replay = api_client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
    assert replay.status_code == 401


@pytest.mark.django_db
def test_logout_blacklists_refresh_token(api_client, user):
    tokens = _login(api_client).json()
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

    logout = api_client.post("/api/auth/logout/", {"refresh": tokens["refresh"]}, format="json")

    assert logout.status_code == 204
    replay = api_client.post("/api/auth/refresh/", {"refresh": tokens["refresh"]}, format="json")
    assert replay.status_code == 401


@pytest.mark.django_db
def test_logout_refuses_another_users_refresh_token(api_client, user, other_user):
    my_tokens = _login(api_client).json()
    other_tokens = RefreshToken.for_user(other_user)
    api_client.credentials(HTTP_AUTHORIZATION=f"Bearer {my_tokens['access']}")

    response = api_client.post("/api/auth/logout/", {"refresh": str(other_tokens)}, format="json")

    assert response.status_code == 403
    replay = api_client.post("/api/auth/refresh/", {"refresh": str(other_tokens)}, format="json")
    assert replay.status_code == 200


@pytest.mark.django_db
def test_logout_requires_auth(api_client, user):
    tokens = _login(api_client).json()

    response = api_client.post("/api/auth/logout/", {"refresh": tokens["refresh"]}, format="json")

    assert response.status_code == 401
