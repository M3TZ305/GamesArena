from django.shortcuts import redirect, render
from django.views.decorators.http import require_GET

from apps.dashboard.services.platform import get_platform_settings
from .services.homepage import get_homepage_context
from .services.search import get_search_context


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
    return render(
        request,
        "main/pages/about.html",
        {"page_title": "About Us"},
    )


@require_GET
def contact(request):
    return render(
        request,
        "main/pages/contact.html",
        {"page_title": "Contact Us"},
    )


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