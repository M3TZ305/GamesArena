from django.shortcuts import render
from django.views.decorators.http import require_GET

from .services.leaderboard import get_leaderboard_context


@require_GET
def leaderboard(request):
    context = get_leaderboard_context(
        category=request.GET.get("category", "players"),
        game_slug=request.GET.get("game", ""),
        period=request.GET.get("period", "all"),
        query=request.GET.get("q", ""),
        page_number=request.GET.get("page", 1),
    )

    return render(
        request,
        "matches/leaderboard.html",
        context,
    )