from django.urls import path

from accounts.api.views import (
    LoginView,
    LogoutView,
    MeView,
    OAuthCallbackView,
    OAuthExchangeView,
    OAuthProvidersView,
    OAuthStartView,
    RefreshView,
    RegisterView,
)

urlpatterns = [
    path("register/", RegisterView.as_view(), name="auth-register"),
    path("login/", LoginView.as_view(), name="auth-login"),
    path("refresh/", RefreshView.as_view(), name="auth-refresh"),
    path("logout/", LogoutView.as_view(), name="auth-logout"),
    path("me/", MeView.as_view(), name="auth-me"),
    path("providers/", OAuthProvidersView.as_view(), name="auth-oauth-providers"),
    path("oauth/exchange/", OAuthExchangeView.as_view(), name="auth-oauth-exchange"),
    path(
        "google/login/", OAuthStartView.as_view(), {"provider": "google"}, name="auth-google-login"
    ),
    path(
        "google/callback/",
        OAuthCallbackView.as_view(),
        {"provider": "google"},
        name="auth-google-callback",
    ),
    path(
        "github/login/", OAuthStartView.as_view(), {"provider": "github"}, name="auth-github-login"
    ),
    path(
        "github/callback/",
        OAuthCallbackView.as_view(),
        {"provider": "github"},
        name="auth-github-callback",
    ),
    path("<str:provider>/login/", OAuthStartView.as_view(), name="auth-oauth-start"),
    path("<str:provider>/callback/", OAuthCallbackView.as_view(), name="auth-oauth-callback"),
]
