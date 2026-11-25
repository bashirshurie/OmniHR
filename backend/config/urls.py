from django.conf import settings
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.views import HealthView

api_v1 = [
    path("", include("apps.accounts.urls")),
    path("", include("apps.audit.urls")),
    path("", include("apps.organization.urls")),
    path("", include("apps.recruitment.urls")),
    path("", include("apps.employees.urls")),
    path("", include("apps.leave.urls")),
    path("", include("apps.attendance.urls")),
    path("", include("apps.payroll.urls")),
    path("", include("apps.performance.urls")),
    path("", include("apps.offboarding.urls")),
    path("", include("apps.reports.urls")),
    path("schema/", SpectacularAPIView.as_view(), name="schema"),
    path("docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]

urlpatterns = [
    path("health/", HealthView.as_view(), name="health"),
    path("api/v1/", include(api_v1)),
    # D-56: never "admin/" (SPA routes live there); prod value is non-guessable, from .env.
    path(settings.DJANGO_ADMIN_URL, admin.site.urls),
]
