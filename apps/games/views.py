from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse

from apps.arena import directory, editor
from .forms import GameForm
from .models import Game


def catalog(request):
    games = Game.objects.annotate(
        squads=Count("teams", distinct=True),
        events=Count("tournaments", filter=~Q(tournaments__status="draft"), distinct=True),
    )
    if not request.user.has_perm("games.change_game"):
        games = games.filter(is_active=True)
    genre = request.GET.get("category")
    platform = request.GET.get("platform")
    if genre:
        games = games.filter(category=genre)
    if platform:
        games = games.filter(platform=platform)
    return directory(request, games.filter(name__icontains=request.GET.get("q", "").strip()).order_by("id"),
                     genres=Game.Genre.choices, platforms=Game.Platform.choices)


def detail(request, slug):
    games = Game.objects.all()
    if not request.user.has_perm("games.change_game"):
        games = games.filter(is_active=True)
    game = get_object_or_404(games, slug=slug)
    return render(request, "games/detail.html", {
        "game": game, "teams": game.teams.annotate(size=Count("members")).order_by("-created_at")[:6],
        "events": game.tournaments.exclude(status="draft").order_by("start_date")[:6],
    })


@login_required
def edit(request, slug=None):
    if not request.user.has_perm("games.change_game" if slug else "games.add_game"):
        raise PermissionDenied
    game = get_object_or_404(Game, slug=slug) if slug else None
    form = GameForm(request.POST if request.method == "POST" else None, request.FILES, instance=game)
    if request.method == "POST" and form.is_valid():
        game = form.save()
        messages.success(request, "Game saved.")
        return redirect(game if game.is_active else "games:list")
    return editor(request, form, "Edit game" if slug else "Add game", "Save game", game or reverse("games:list"))


@login_required
@permission_required("games.delete_game", raise_exception=True)
def delete(request, slug):
    game = get_object_or_404(Game, slug=slug)
    if request.method == "POST":
        try:
            game.delete()
        except ProtectedError:
            messages.error(request, "This game has teams or events. Archive it instead.")
            return redirect("games:list")
        messages.success(request, "Game deleted.")
        return redirect("games:list")
    return render(request, "arena/delete.html", {"object": game})
