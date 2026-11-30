from django.conf import settings
from django.contrib import admin
from django.urls import include, path, re_path
from django.views.generic import TemplateView

urlpatterns = [
    path("django-admin/", admin.site.urls),
    path("api/", include("users.urls")),
    path("api/", include("automation.urls")),
    path("api/", include("integrations.urls")),
    path("api/", include("leads.urls")),
]

if settings.FRONTEND_DIST.exists():
    # Single-page app: every non-API URL returns the React index.html.
    urlpatterns += [
        re_path(
            r"^(?!api/|django-admin/|static/).*$",
            TemplateView.as_view(template_name="index.html"),
            name="spa",
        ),
    ]
