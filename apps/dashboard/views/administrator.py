from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from apps.accounts.models import OrganizerApplication

from ..permissions import dashboard_role_required
from ..services.statistics import (
    get_administrator_statistics,
    get_user_growth,
)


@never_cache
@login_required
@require_GET
@dashboard_role_required("administrator")
def overview(request):
    stats = get_administrator_statistics()

    can_review = request.user.has_perm(
        "accounts.review_organizer_application"
    )

    applications = []

    if can_review:
        applications = (
            OrganizerApplication.objects.filter(
                status=OrganizerApplication.Status.PENDING,
            )
            .select_related("user")
            .order_by("-created_at")[:5]
        )

    return render(
        request,
        "dashboard/administrator/overview.html",
        {
            "dashboard_role": "administrator",
            "active_page": "overview",
            "page_title": "Overview",
            "stats": stats,
            "user_growth": get_user_growth(),
            "applications": applications,
            "can_review": can_review,
        },
    )