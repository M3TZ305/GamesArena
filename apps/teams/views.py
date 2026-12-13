from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, F
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.http import require_POST

from apps.arena import directory, editor
from apps.games.models import Game
from apps.tournaments.models import TournamentRegistration
from . import services
from .forms import TeamForm
from .models import Team


def catalog(request):
    teams = Team.objects.select_related("game").annotate(size=Count("members")).order_by("-created_at")
    if game := request.GET.get("game"):
        teams = teams.filter(game__slug=game)
    if request.GET.get("scope") == "open":
        teams = teams.filter(is_recruiting=True, size__lt=F("game__team_size"))
    if request.GET.get("scope") == "mine":
        teams = teams.filter(members=request.user) if request.user.is_authenticated else teams.none()
    invitations = []
    if request.user.is_authenticated:
        invitations = request.user.team_requests.filter(kind="invite", status="pending").select_related("team")
    return directory(request, teams.filter(name__icontains=request.GET.get("q", "").strip()),
                     games=Game.objects.filter(is_active=True), invitations=invitations)


def detail(request, slug):
    team = get_object_or_404(Team.objects.select_related("game", "captain"), slug=slug)
    captain = team.captain_id == request.user.pk
    members = list(team.members.order_by("username"))
    pending = team.requests.filter(status="pending").select_related("user")
    return render(request, "teams/detail.html", {
        "team": team, "game": team.game, "captain": captain, "members": members,
        "member": request.user in members, "locked": services.locked(team),
        "requests": pending if captain else pending.filter(user_id=request.user.pk),
        "entries": team.registrations.select_related("tournament").exclude(tournament__status="draft").filter(
            status__in=TournamentRegistration.Status.values if captain else ["accepted"]),
    })


@login_required
def edit(request, slug=None):
    team = get_object_or_404(Team, slug=slug, captain=request.user) if slug else None
    game = Game.objects.filter(slug=request.GET.get("game"), is_active=True).first()
    form = TeamForm(request.POST if request.method == "POST" else None, request.FILES,
                    instance=team, initial={} if team else {"game": game})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            obj = form.save(commit=False)
            obj.captain = request.user
            obj.save()
            if not team:
                obj.members.add(request.user)
        messages.success(request, "Team saved.")
        return redirect(obj)
    return editor(request, form, "Edit team" if team else "Create team", "Save team", team or reverse("teams:list"))


@login_required
@require_POST
def action(request, slug):
    team = get_object_or_404(Team, slug=slug)
    try:
        result = services.act(team.pk, request.user, request.POST.get("action"), request.POST)
    except ValidationError as error:
        messages.error(request, error.messages[0])
    except (ValueError, OverflowError, IntegrityError, Team.DoesNotExist):
        messages.error(request, "The request is unavailable. Refresh and try again.")
    else:
        messages.success(request, result)
    return redirect(team)


@login_required
def delete(request, slug):
    team = get_object_or_404(Team, slug=slug, captain=request.user)
    if request.method == "POST":
        try:
            team.delete()
        except ProtectedError:
            messages.error(request, "Teams with competition history cannot be deleted.")
            return redirect(team)
        messages.success(request, "Team deleted.")
        return redirect("teams:list")
    return render(request, "arena/delete.html", {"object": team})
