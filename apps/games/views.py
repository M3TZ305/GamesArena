from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.arena import editor
from apps.teams import services as team_services
from . import hub
from .forms import GameForm, PlayerForm
from .models import Game, PlayerGameProfile


def catalog(request):
    return render(request, "games/list.html", hub.discover(request))


def detail(request, slug):
    game = next((g for g in hub.collection(request.user) if g.slug == slug), None)
    if not game:
        from django.http import Http404
        raise Http404
    response = render(request, "games/detail.html", hub.hub(request, game))
    if game.is_active:
        recent = [game.slug] + [g.slug for g in hub.recent(request) if g != game][:3]
        response.set_signed_cookie("recent_games", "|".join(recent), max_age=30*86400,
                                   httponly=True, samesite="Lax", secure=request.is_secure())
    return response


def compare(request):
    games = [g for g in hub.collection(request.user) if g.is_active]
    pools = hub.prize_totals()
    for game in games:
        game.metrics = [("Players", game.player_count), ("Teams", game.squads),
                        ("Recruiting", game.recruiting_count), ("Open events", game.open_count),
                        ("Live events", game.live), ("Activity / 7 days", game.activity),
                        ("Total prizes (SAR)", pools.get(game.pk, 0))]
    return render(request, "arena/comparison.html", hub.comparison(request, games, "Games"))


@login_required
def profile(request, slug):
    game = get_object_or_404(Game, slug=slug, is_active=True)
    record = game.players.filter(user=request.user).first()
    if request.method == "POST" and request.POST.get("action") == "delete":
        if record:
            record.delete()
            messages.success(request, "Your game profile was removed.")
        return redirect(game)
    form = PlayerForm(request.POST if request.method == "POST" else None, game=game,
                      instance=record or PlayerGameProfile(game=game, user=request.user),
                      initial={} if record else {"alias": request.user.username})
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Your game profile was saved.")
        return redirect(game.get_absolute_url() + "?tab=teams&open=1")
    return render(request, "games/profile.html", {"game": game, "form": form, "profile": record})


@login_required
@require_POST
def invite(request, slug):
    game = get_object_or_404(Game, slug=slug, is_active=True)
    team = None
    try:
        team = get_object_or_404(game.teams, captain=request.user, pk=request.POST.get("team"))
        player = get_object_or_404(game.players, pk=request.POST.get("profile"), looking=True, user__is_active=True)
        if player.preferred_mode_id and player.preferred_mode.team_size != team.capacity:
            raise ValidationError("Choose a team with the player's preferred mode.")
        result = team_services.act(team.pk, request.user, "invite", {"username": player.user.username})
        messages.success(request, result)
    except ValidationError as error:
        messages.error(request, error.messages[0])
    except (ValueError, IntegrityError, OverflowError):
        messages.error(request, "This invitation is no longer available.")
    if request.POST.get("origin") == "agents":
        return redirect(reverse("teams:list", query={"scope": "players", "game": game.slug}))
    if request.POST.get("origin") == "roster" and team:
        return redirect(team.get_absolute_url() + "?tab=recruit")
    return redirect(game.get_absolute_url() + "?tab=players")


@login_required
@require_POST
def save_game(request, slug):
    game = get_object_or_404(Game, slug=slug, is_active=True)
    action = request.POST.get("action")
    if action == "save":
        game.saved_by.add(request.user)
        messages.success(request, f"{game} added to your favorites.")
    elif action == "remove":
        game.saved_by.remove(request.user)
        messages.success(request, f"{game} removed from your favorites.")
    else:
        messages.error(request, "Select a valid action.")
    if request.POST.get("directory"):
        return redirect(reverse("games:list", query=request.GET))
    return redirect(game)


@login_required
def edit(request, slug=None):
    if not request.user.has_perm("games.change_game" if slug else "games.add_game"):
        raise PermissionDenied
    game = get_object_or_404(Game, slug=slug) if slug else None
    form = GameForm(request.POST if request.method == "POST" else None, request.FILES or None, instance=game)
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
