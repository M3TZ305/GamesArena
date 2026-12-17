from django.contrib.auth.decorators import login_required, permission_required
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from ..permissions import dashboard_role_required, get_dashboard_role
from ..services import workspace
from .workspaces import moderator


@never_cache
@login_required
@require_GET
@dashboard_role_required("administrator", "moderator")
def overview(request):
    if get_dashboard_role(request.user) == "moderator":
        return moderator(request)
    data = workspace.overview(request.user)
    if request.user.has_perm("tournaments.view_tournamentregistration"):
        data.update(workspace.analytics(request))
    return render(request, "dashboard/administrator/overview.html", {
        "dashboard_role": get_dashboard_role(request.user), "active_page": "overview",
        "page_title": "Overview", **data,
    })


@never_cache
@login_required
@require_GET
@dashboard_role_required("administrator")
@permission_required("tournaments.view_tournamentregistration", raise_exception=True)
def analytics(request):
    return render(request, "dashboard/administrator/overview.html", {
        "dashboard_role": get_dashboard_role(request.user), "active_page": "analytics",
        "page_title": "Analytics", **workspace.analytics(request),
    })
