import secrets
from urllib.parse import urlencode

from django.conf import settings
from django.http import HttpResponseRedirect
from drf_spectacular.utils import extend_schema
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from accounts.api.serializers import (
    LoginResponseSerializer,
    LoginSerializer,
    LogoutSerializer,
    RegisterSerializer,
    UserSerializer,
)
from accounts.services.oauth import (
    OAuthFailure,
    begin_oauth,
    complete_callback,
    exchange_login_grant,
    provider_configured,
)


class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_register"

    @extend_schema(request=RegisterSerializer, responses={201: UserSerializer})
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class LoginView(TokenObtainPairView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_login"
    serializer_class = LoginSerializer

    @extend_schema(request=LoginSerializer, responses={200: LoginResponseSerializer})
    def post(self, request, *args, **kwargs):
        return super().post(request, *args, **kwargs)


class RefreshView(TokenRefreshView):
    authentication_classes = []
    permission_classes = [AllowAny]


class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(request=LogoutSerializer, responses={204: None})
    def post(self, request):
        serializer = LogoutSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(status=status.HTTP_204_NO_CONTENT)


class MeView(generics.RetrieveUpdateAPIView):
    serializer_class = UserSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_object(self):
        return self.request.user


class OAuthProvidersView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        return Response(
            {
                "google": provider_configured("google"),
                "github": provider_configured("github"),
                "github_private_access": bool(settings.GITHUB_TOKEN_ENCRYPTION_KEY),
            }
        )


class OAuthStartView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "oauth"

    def get(self, request, provider):
        if provider not in {"google", "github"}:
            return Response({"message": "Fournisseur de connexion non pris en charge."}, status=404)
        try:
            url = begin_oauth(provider)
            response = HttpResponseRedirect(url)
            from urllib.parse import parse_qs, urlsplit

            state = parse_qs(urlsplit(url).query)["state"][0]
            response.set_cookie(
                f"oauth_state_{provider}",
                state,
                max_age=600,
                httponly=True,
                secure=settings.OAUTH_COOKIE_SECURE,
                samesite="Lax",
                path=f"/api/auth/{provider}/callback/",
            )
            return response
        except OAuthFailure as exc:
            return HttpResponseRedirect(
                f"{settings.FRONTEND_URL}/login?{urlencode({'oauth_error': str(exc)})}"
            )


class OAuthCallbackView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "oauth"

    def get(self, request, provider):
        if provider not in {"google", "github"}:
            return Response({"message": "Fournisseur de connexion non pris en charge."}, status=404)
        supplied_state = request.query_params.get("state", "")
        stored_state = request.COOKIES.get(f"oauth_state_{provider}", "")
        if not stored_state or not secrets.compare_digest(supplied_state, stored_state):
            response = HttpResponseRedirect(
                f"{settings.FRONTEND_URL}/login?oauth_error=La+v%C3%A9rification+de+s%C3%A9curit%C3%A9+OAuth+a+%C3%A9chou%C3%A9."
            )
            response.delete_cookie(
                f"oauth_state_{provider}", path=f"/api/auth/{provider}/callback/"
            )
            return response
        if request.query_params.get("error"):
            message = "Connexion refusée. Vous pouvez réessayer ou utiliser votre e-mail."
            response = HttpResponseRedirect(
                f"{settings.FRONTEND_URL}/login?{urlencode({'oauth_error': message})}"
            )
            response.delete_cookie(
                f"oauth_state_{provider}", path=f"/api/auth/{provider}/callback/"
            )
            return response
        try:
            code, intent = complete_callback(
                provider,
                code=request.query_params.get("code", ""),
                state=request.query_params.get("state", ""),
            )
            if intent == "github_private":
                response = HttpResponseRedirect(
                    f"{settings.FRONTEND_URL}/oauth/callback#github_private=connected"
                )
            else:
                response = HttpResponseRedirect(
                    f"{settings.FRONTEND_URL}/oauth/callback#code={code}"
                )
            response.delete_cookie(
                f"oauth_state_{provider}", path=f"/api/auth/{provider}/callback/"
            )
            return response
        except OAuthFailure as exc:
            params = urlencode({"oauth_error": str(exc)})
            response = HttpResponseRedirect(f"{settings.FRONTEND_URL}/login?{params}")
            response.delete_cookie(
                f"oauth_state_{provider}", path=f"/api/auth/{provider}/callback/"
            )
            return response


class OAuthExchangeView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "oauth"

    def post(self, request):
        try:
            return Response(exchange_login_grant(request.data.get("code", "")))
        except OAuthFailure as exc:
            return Response({"message": str(exc)}, status=400)
