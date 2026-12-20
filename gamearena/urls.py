"""
URL configuration for gamearena project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""
from django.conf import settings
from django.conf.urls.static import static
from django.urls import include, path

handler400 = "apps.main.errors.bad_request"
handler403 = "apps.main.errors.forbidden"
handler404 = "apps.main.errors.missing"
handler500 = "apps.main.errors.server_error"

urlpatterns = [
    path("games/", include("apps.games.urls")),
    path("teams/", include("apps.teams.urls")),
    path("tournaments/", include("apps.tournaments.urls")),
    path("matches/", include("apps.matches.urls")),
    path("accounts/", include("apps.accounts.urls")),
    path("notifications/", include("apps.notifications.urls")),
    path("dashboard/", include("apps.dashboard.urls")),
    path("", include("apps.main.urls")),
]

if settings.DEBUG and not settings.USE_R2_STORAGE:
    urlpatterns += static(
        settings.MEDIA_URL,
        document_root=settings.MEDIA_ROOT,
    )