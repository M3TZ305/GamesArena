from django.contrib.auth.decorators import (
    login_required,
    permission_required,
)
from django.shortcuts import redirect
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from ..permissions import dashboard_role_required


@never_cache
@login_required
@require_GET
@dashboard_role_required("organizer")
@permission_required(
    "tournaments.add_tournament",
    raise_exception=True,
)
def overview(request):
    return redirect("tournaments:dashboard")