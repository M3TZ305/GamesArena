from pathlib import Path

from .health import health
from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.http import Http404
from django.views.static import serve
from django.urls import include, path

handler400 = "apps.main.errors.bad_request"
handler403 = "apps.main.errors.forbidden"
handler404 = "apps.main.errors.missing"
handler500 = "apps.main.errors.server_error"

urlpatterns = [
    path('healthz/', health),
    path("admin/", admin.site.urls),
    path("games/", include("apps.games.urls")),
    path("teams/", include("apps.teams.urls")),
    path("tournaments/", include("apps.tournaments.urls")),
    path("matches/", include("apps.matches.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("dashboard/", include("apps.dashboard.urls")),
    path("", include("apps.main.urls")),
]


def public_media(request, path, document_root):
    # Match evidence is served only by the authorized tournament view.
    root = Path(document_root).resolve()
    if (root / path).resolve().is_relative_to(root / "results"):
        raise Http404
    return serve(request, path, document_root=document_root)


if settings.DEBUG and not settings.USE_R2_STORAGE:
    urlpatterns += static(
        settings.MEDIA_URL, view=public_media,
        document_root=settings.MEDIA_ROOT,
    )
