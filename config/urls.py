from django.contrib import admin
from django.urls import path, include

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/core/", include("core.urls")),
    path("api/v1/user/", include("apps.user.user_urls")),
    path("api/v1/auth/", include("apps.user.auth_urls")),
    path("api/v1/production/", include("apps.production.urls")),
    path("api/v1/satellites/", include("apps.satellites.urls")),
    path("api/v1/satellites/", include("apps.production.satellite_urls")),
    path("api/v1/stamping/", include("apps.stamping.urls")),
    path("api/v1/dashboard/", include("apps.common.urls")),
    path("api/v1/integration/", include("apps.integration.urls")),
    path("api/v1/system-monitoring/", include("apps.system_monitoring.urls")),
]

handler404 = "core.exceptions.api_not_found"
handler500 = "core.exceptions.api_server_error"
