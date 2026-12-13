from urllib.parse import parse_qs, urlsplit

import pytest
from django.test import override_settings

from accounts.models import OAuthIdentity, OAuthTransaction, User
from accounts.services import oauth
from accounts.services.oauth import OAuthFailure


@pytest.mark.django_db
@override_settings(GOOGLE_OAUTH_CLIENT_ID="", GOOGLE_OAUTH_CLIENT_SECRET="")
def test_unconfigured_oauth_provider_is_reported_disabled(api_client):
    response = api_client.get("/api/auth/providers/")
    assert response.status_code == 200
    assert response.json()["google"] is False
    assert response.json()["github"] is False


@pytest.mark.django_db
def test_oauth_callback_requires_browser_bound_state_cookie(api_client):
    response = api_client.get("/api/auth/google/callback/?code=anything&state=anything")
    assert response.status_code == 302
    assert "oauth_error" in response["Location"]


@pytest.mark.django_db
@override_settings(
    GOOGLE_OAUTH_CLIENT_ID="google-client", GOOGLE_OAUTH_CLIENT_SECRET="google-secret"
)
def test_google_start_creates_pkce_and_state_transaction():
    url = oauth.begin_oauth("google")
    query = parse_qs(urlsplit(url).query)
    transaction = OAuthTransaction.objects.get(provider="google")
    assert query["state"][0]
    assert query["code_challenge_method"] == ["S256"]
    assert transaction.code_verifier
    assert "openid email profile" in query["scope"]


@pytest.mark.django_db
@override_settings(
    GOOGLE_OAUTH_CLIENT_ID="google-client", GOOGLE_OAUTH_CLIENT_SECRET="google-secret"
)
def test_oauth_state_is_one_time_and_verified_identity_creates_jwt_user(monkeypatch):
    url = oauth.begin_oauth("google")
    state = parse_qs(urlsplit(url).query)["state"][0]
    monkeypatch.setattr(
        oauth,
        "_exchange",
        lambda *_args: {
            "id": "google-subject",
            "email": "new@example.com",
            "verified": True,
            "name": "New User",
            "login": "",
            "token": "not-saved",
        },
    )
    grant, intent = oauth.complete_callback("google", code="provider-code", state=state)
    assert intent == "login"
    assert User.objects.get(email="new@example.com")
    assert OAuthIdentity.objects.get(provider="google", provider_user_id="google-subject")
    assert oauth.exchange_login_grant(grant)["user"]["email"] == "new@example.com"
    with pytest.raises(OAuthFailure, match="déjà été utilisée"):
        oauth.complete_callback("google", code="provider-code", state=state)


@pytest.mark.django_db
@override_settings(
    GITHUB_OAUTH_CLIENT_ID="github-client", GITHUB_OAUTH_CLIENT_SECRET="github-secret"
)
def test_github_links_existing_email_only_when_provider_verified(monkeypatch):
    existing = User.objects.create_user(
        email="person@example.com", password="Strong-Password-123", display_name="Existing"
    )
    url = oauth.begin_oauth("github")
    state = parse_qs(urlsplit(url).query)["state"][0]
    monkeypatch.setattr(
        oauth,
        "_exchange",
        lambda *_args: {
            "id": "42",
            "email": existing.email,
            "verified": True,
            "name": "Person",
            "login": "octocat",
            "token": "unused",
        },
    )
    _, _ = oauth.complete_callback("github", code="provider-code", state=state)
    identity = OAuthIdentity.objects.get(provider="github", provider_user_id="42")
    assert identity.user_id == existing.id


@pytest.mark.django_db
@override_settings(
    GITHUB_OAUTH_CLIENT_ID="github-client", GITHUB_OAUTH_CLIENT_SECRET="github-secret"
)
def test_oauth_refuses_unverified_email(monkeypatch):
    url = oauth.begin_oauth("github")
    state = parse_qs(urlsplit(url).query)["state"][0]
    monkeypatch.setattr(
        oauth,
        "_exchange",
        lambda *_args: {
            "id": "42",
            "email": "person@example.com",
            "verified": False,
            "name": "Person",
            "login": "octocat",
            "token": "unused",
        },
    )
    with pytest.raises(OAuthFailure, match="adresse e-mail vérifiée"):
        oauth.complete_callback("github", code="provider-code", state=state)
    assert not User.objects.filter(email="person@example.com").exists()


@pytest.mark.django_db
@override_settings(
    GITHUB_OAUTH_CLIENT_ID="github-client",
    GITHUB_OAUTH_CLIENT_SECRET="github-secret",
    GITHUB_TOKEN_ENCRYPTION_KEY="local-test-key",
)
def test_private_access_is_not_stored_without_repo_scope(monkeypatch, user):
    OAuthIdentity.objects.create(
        provider="github",
        provider_user_id="private-user",
        provider_login="octocat",
        user=user,
    )
    url = oauth.begin_oauth("github", intent="private", user=user)
    state = parse_qs(urlsplit(url).query)["state"][0]
    monkeypatch.setattr(
        oauth,
        "_exchange",
        lambda *_args: {
            "id": "private-user",
            "email": user.email,
            "verified": True,
            "name": user.display_name,
            "login": "octocat",
            "token": "must-not-be-stored",
            "scope": "read:user user:email",
        },
    )
    with pytest.raises(OAuthFailure, match="n'a pas accordé l'accès"):
        oauth.complete_callback("github", code="provider-code", state=state)
    assert not OAuthIdentity.objects.get(user=user, provider="github").encrypted_access_token
