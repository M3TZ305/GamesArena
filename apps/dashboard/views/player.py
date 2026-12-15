from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from apps.notifications.services.in_app import get_notifications

from ..permissions import (
    dashboard_role_required,
    get_dashboard_role,
)
from ..services.statistics import get_player_statistics


@never_cache
@login_required
@require_GET
@dashboard_role_required("player", "organizer")
def overview(request):
    stats = get_player_statistics(request.user)

    notifications = get_notifications(
        request.user
    )[:5]

    return render(
        request,
        "dashboard/player/overview.html",
        {
            "dashboard_role": get_dashboard_role(request.user),
            "active_page": "player",
            "page_title": "Player Overview",
            "stats": stats,
            "recent_notifications": notifications,
        },
    )