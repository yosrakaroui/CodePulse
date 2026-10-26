from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView
from rest_framework.permissions import AllowAny

handler404 = "common.api.exceptions.api_404"
handler500 = "common.api.exceptions.api_500"

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/health/", include("common.api.urls")),
    path("api/auth/", include("accounts.api.urls")),
    path("api/projects/", include("projects.api.urls")),
    path("api/", include("analysis.api.urls")),
    path("api/", include("findings.api.urls")),
    path("api/", include("dashboard.api.urls")),
    path("api/", include("testing.api.urls")),
    path("api/", include("reports.api.urls")),
    path("api/", include("integrations.api.urls")),
    path("api/", include("assistant.api.urls")),
]

if settings.ENABLE_API_DOCS:
    urlpatterns += [
        path(
            "api/schema/",
            SpectacularAPIView.as_view(permission_classes=[AllowAny]),
            name="api-schema",
        ),
        path(
            "api/docs/",
            SpectacularSwaggerView.as_view(url_name="api-schema", permission_classes=[AllowAny]),
            name="api-docs",
        ),
    ]
