from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from ..permissions import get_dashboard_role


@never_cache
@login_required
@require_GET
def index(request):
    role = get_dashboard_role(request.user)

    destinations = {
        "administrator": "dashboard:administrator",
        "organizer": "dashboard:organizer",
        "player": "dashboard:player",
    }

    return redirect(
        destinations.get(role, "accounts:profile")
    )