"""Provider OAuth handling. Tokens stay on the server and state is single use."""

from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import timedelta
from urllib.parse import urlencode

import requests
from cryptography.fernet import Fernet
from django.conf import settings
from django.contrib.auth import get_user_model
from django.db import transaction
from django.utils import timezone

from accounts.api.serializers import LoginSerializer, UserSerializer
from accounts.models import OAuthIdentity, OAuthLoginGrant, OAuthTransaction

User = get_user_model()


class OAuthFailure(Exception):
    pass


def provider_configured(provider: str) -> bool:
    if provider not in {"google", "github"}:
        return False
    prefix = provider.upper()
    return bool(
        getattr(settings, f"{prefix}_OAUTH_CLIENT_ID")
        and getattr(settings, f"{prefix}_OAUTH_CLIENT_SECRET")
    )


def _pkce_pair() -> tuple[str, str]:
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    )
    return verifier, challenge


def begin_oauth(provider: str, *, intent: str = "login", user=None) -> str:
    if not provider_configured(provider):
        raise OAuthFailure(f"La connexion {provider.title()} n'est pas configurée sur ce serveur.")
    state = secrets.token_urlsafe(32)
    OAuthTransaction.objects.filter(created_at__lt=timezone.now() - timedelta(minutes=10)).delete()
    OAuthLoginGrant.objects.filter(expires_at__lt=timezone.now() - timedelta(hours=1)).delete()
    verifier, challenge = _pkce_pair() if provider == "google" else ("", "")
    OAuthTransaction.objects.create(
        provider=provider,
        intent=intent,
        state_hash=hashlib.sha256(state.encode()).hexdigest(),
        user=user,
        code_verifier=verifier,
    )
    client_id = getattr(settings, f"{provider.upper()}_OAUTH_CLIENT_ID")
    callback = f"{settings.OAUTH_REDIRECT_BASE_URL}/api/auth/{provider}/callback/"
    if provider == "google":
        params = {
            "client_id": client_id,
            "redirect_uri": callback,
            "response_type": "code",
            "scope": "openid email profile",
            "state": state,
            "code_challenge": challenge,
            "code_challenge_method": "S256",
            "access_type": "online",
        }
        url = "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)
    else:
        scope = "read:user user:email" + (" repo" if intent == "private" else "")
        params = {
            "client_id": client_id,
            "redirect_uri": callback,
            "response_type": "code",
            "scope": scope,
            "state": state,
        }
        url = "https://github.com/login/oauth/authorize?" + urlencode(params)
    return url


def _consume_transaction(provider: str, state: str) -> OAuthTransaction:
    if not state or len(state) > 200:
        raise OAuthFailure("La vérification de sécurité OAuth a échoué. Réessayez.")
    state_hash = hashlib.sha256(state.encode()).hexdigest()
    cutoff = timezone.now() - timedelta(minutes=10)
    with transaction.atomic():
        item = (
            OAuthTransaction.objects.select_for_update()
            .filter(provider=provider, state_hash=state_hash, created_at__gte=cutoff)
            .first()
        )
        if item is None:
            raise OAuthFailure("La vérification de sécurité OAuth a échoué ou a déjà été utilisée.")
        item.delete()
        return item


def _exchange(provider: str, code: str, verifier: str = "") -> dict:
    callback = f"{settings.OAUTH_REDIRECT_BASE_URL}/api/auth/{provider}/callback/"
    timeout = settings.OAUTH_HTTP_TIMEOUT_SECONDS
    if provider == "google":
        response = requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.GOOGLE_OAUTH_CLIENT_ID,
                "client_secret": settings.GOOGLE_OAUTH_CLIENT_SECRET,
                "redirect_uri": callback,
                "grant_type": "authorization_code",
                "code_verifier": verifier,
            },
            timeout=timeout,
            allow_redirects=False,
        )
        if response.status_code != 200:
            raise OAuthFailure("Google n'a pas pu terminer la connexion.")
        token = response.json().get("access_token")
        info = requests.get(
            "https://openidconnect.googleapis.com/v1/userinfo",
            headers={"Authorization": f"Bearer {token}"},
            timeout=timeout,
            allow_redirects=False,
        )
        if info.status_code != 200:
            raise OAuthFailure("Google n'a pas renvoyé les informations du compte.")
        data = info.json()
        if not data.get("sub") or not data.get("email") or data.get("email_verified") is not True:
            raise OAuthFailure("Google doit fournir une adresse e-mail vérifiée.")
        return {
            "id": str(data["sub"]),
            "email": data["email"],
            "verified": True,
            "name": data.get("name", ""),
            "login": "",
            "token": token,
        }

    response = requests.post(
        "https://github.com/login/oauth/access_token",
        headers={"Accept": "application/json"},
        data={
            "code": code,
            "client_id": settings.GITHUB_OAUTH_CLIENT_ID,
            "client_secret": settings.GITHUB_OAUTH_CLIENT_SECRET,
            "redirect_uri": callback,
        },
        timeout=timeout,
        allow_redirects=False,
    )
    payload = response.json() if response.status_code == 200 else {}
    token = payload.get("access_token")
    if not token:
        raise OAuthFailure("GitHub n'a pas pu terminer la connexion.")
    headers = {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }
    user_response = requests.get(
        "https://api.github.com/user", headers=headers, timeout=timeout, allow_redirects=False
    )
    email_response = requests.get(
        "https://api.github.com/user/emails",
        headers=headers,
        timeout=timeout,
        allow_redirects=False,
    )
    if user_response.status_code != 200 or email_response.status_code != 200:
        raise OAuthFailure("GitHub n'a pas renvoyé les informations du compte.")
    user_data = user_response.json()
    email_item = next(
        (
            entry
            for entry in email_response.json()
            if entry.get("primary") is True and entry.get("verified") is True
        ),
        None,
    )
    if not user_data.get("id") or not email_item:
        raise OAuthFailure("GitHub doit fournir une adresse principale vérifiée.")
    return {
        "id": str(user_data["id"]),
        "email": email_item["email"],
        "verified": True,
        "name": user_data.get("name") or user_data.get("login", ""),
        "login": user_data.get("login", ""),
        "token": token,
        "scope": payload.get("scope", ""),
    }


def _fernet() -> Fernet:
    if not settings.GITHUB_TOKEN_ENCRYPTION_KEY:
        raise OAuthFailure("Le stockage sécurisé des accès privés GitHub n'est pas configuré.")
    digest = hashlib.sha256(settings.GITHUB_TOKEN_ENCRYPTION_KEY.encode()).digest()
    return Fernet(base64.urlsafe_b64encode(digest))


def complete_callback(provider: str, *, code: str, state: str) -> tuple[str, str]:
    tx = _consume_transaction(provider, state)
    if not code or len(code) > 2048:
        raise OAuthFailure("Le fournisseur n'a pas renvoyé de code valide.")
    try:
        profile = _exchange(provider, code, tx.code_verifier)
    except Exception as exc:
        raise OAuthFailure(
            f"{provider.title()} est temporairement indisponible. Réessayez."
        ) from exc
    if profile.get("verified") is not True or not profile.get("email"):
        raise OAuthFailure("Le fournisseur doit fournir une adresse e-mail vérifiée.")
    if tx.intent == "private":
        if not tx.user_id or provider != "github":
            raise OAuthFailure("Cette autorisation n'est pas valide.")
        if "repo" not in profile.get("scope", "").split():
            raise OAuthFailure("GitHub n'a pas accordé l'accès aux dépôts privés.")
        identity = OAuthIdentity.objects.filter(
            provider="github", provider_user_id=profile["id"]
        ).first()
        if not identity or identity.user_id != tx.user_id:
            raise OAuthFailure("Le compte GitHub autorisé ne correspond pas au compte connecté.")
        identity.encrypted_access_token = _fernet().encrypt(profile["token"].encode()).decode()
        identity.save(update_fields=["encrypted_access_token", "updated_at"])
        return "", "github_private"

    with transaction.atomic():
        identity = (
            OAuthIdentity.objects.select_for_update()
            .filter(provider=provider, provider_user_id=profile["id"])
            .first()
        )
        if identity:
            user = identity.user
        else:
            email = profile["email"].strip().lower()
            user = User.objects.filter(email__iexact=email).first()
            if user is None:
                user = User.objects.create_user(email=email, display_name=profile["name"][:150])
            identity = OAuthIdentity.objects.create(
                user=user,
                provider=provider,
                provider_user_id=profile["id"],
                provider_login=profile["login"],
                email_verified=profile["verified"],
            )
        raw_code = secrets.token_urlsafe(32)
        OAuthLoginGrant.objects.create(
            user=user,
            code_hash=hashlib.sha256(raw_code.encode()).hexdigest(),
            expires_at=timezone.now() + timedelta(minutes=2),
        )
    return raw_code, "login"


def exchange_login_grant(raw_code: str) -> dict:
    if not raw_code or len(raw_code) > 200:
        raise OAuthFailure("Le code de connexion est invalide ou expiré.")
    digest = hashlib.sha256(raw_code.encode()).hexdigest()
    with transaction.atomic():
        grant = (
            OAuthLoginGrant.objects.select_for_update()
            .filter(code_hash=digest, consumed_at__isnull=True, expires_at__gt=timezone.now())
            .first()
        )
        if not grant:
            raise OAuthFailure("Le code de connexion est invalide, expiré ou déjà utilisé.")
        grant.consumed_at = timezone.now()
        grant.save(update_fields=["consumed_at"])
        user = grant.user
    refresh = LoginSerializer.get_token(user)
    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
        "user": UserSerializer(user).data,
    }


def decrypt_github_token(identity: OAuthIdentity) -> str:
    if not identity.encrypted_access_token:
        return ""
    return _fernet().decrypt(identity.encrypted_access_token.encode()).decode()


def get_github_identity(user):
    return OAuthIdentity.objects.filter(provider="github", user=user).first()


def has_github_identity(user) -> bool:
    return OAuthIdentity.objects.filter(provider="github", user=user).exists()


def clear_github_token(identity: OAuthIdentity) -> None:
    identity.encrypted_access_token = ""
    identity.save(update_fields=["encrypted_access_token", "updated_at"])
