from django.contrib import messages
from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET, require_http_methods

from apps.accounts.rate_limits import rate_limit
from apps.dashboard.services.platform import get_platform_settings
from apps.games.models import Game

from .forms import TicketForm
from .models import Ticket
from .services.homepage import get_community_counts, get_homepage_context, visible_tournaments
from .services.search import get_search_context
from .services.support import STORAGE_ERRORS, submit_ticket, ticket_nav_label


@require_GET
def home(request):
    context = get_homepage_context(
        request.user, request.GET.get("events", "all"),
        get_platform_settings().tournament_registration_enabled,
    )

    return render(
        request,
        "main/home.html",
        context,
    )


@require_GET
def search(request):
    context = get_search_context(
        query=request.GET.get("q", ""),
        category=request.GET.get("category", "all"),
        page_number=request.GET.get("page", 1),
    )

    return render(
        request,
        "main/search.html",
        context,
    )


@require_GET
def about(request):
    players, teams = get_community_counts()
    statistics = (
        ("Games", Game.objects.filter(is_active=True).count(), "controller", "games:list"),
        ("Teams", teams, "people", "teams:list"),
        ("Tournaments", visible_tournaments().count(), "trophy", "tournaments:list"),
        ("Players", players, "person", "teams:community"),
    )
    return render(
        request,
        "main/pages/about.html",
        {"statistics": statistics},
    )


@require_http_methods(["GET", "POST"])
@rate_limit("support", 20, 3600, field="guest_email", field_limit=5)
def contact(request):
    category = request.GET.get("category")
    if category not in Ticket.Category.values:
        category = Ticket.Category.GENERAL
    form = TicketForm(
        request.POST if request.method == "POST" else None, request.FILES or None,
        user=request.user, initial={"category": category},
    )
    if request.method == "POST" and form.is_valid():
        try:
            item = submit_ticket(form)
        except STORAGE_ERRORS:
            if not request.FILES:
                raise
            form.add_error("attachment", "Upload failed. Select the screenshot again or submit without it.")
        else:
            if request.user.is_authenticated:
                messages.success(request, f"Request {item.reference} received. Track our response here.")
                return redirect("dashboard:ticket", pk=item.pk)
            messages.success(request, f"Request {item.reference} received. Keep this number. We will reply by email.")
            return redirect("main:contact")
    return render(request, "main/pages/contact.html", {
        "page_title": "Contact & Support", "form": form, "ticket_label": ticket_nav_label(request.user),
    })


@require_GET
def support(request):
    return redirect("main:contact")


@require_GET
def terms(request):
    return render(
        request,
        "main/pages/terms.html",
        {"page_title": "Terms of Service"},
    )


@require_GET
def privacy(request):
    return render(
        request,
        "main/pages/privacy.html",
        {"page_title": "Privacy Policy"},
    )