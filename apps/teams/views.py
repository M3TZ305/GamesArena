from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.db.models.deletion import ProtectedError
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.games.models import Game
from . import community, discovery, readiness, services
from .forms import TeamForm
from .models import Attendance, Team


def catalog(request):
    scope = request.GET.get("scope", "")
    if scope not in {"", "open", "fit", "mine", "requests", "saved", "players"}:
        scope = ""
    if scope not in ("", "open") and not request.user.is_authenticated:
        return redirect(reverse("accounts:login", query={"next": request.get_full_path()}))
    return render(request, "teams/list.html", discovery.directory(request, scope))


def detail(request, slug):
    user = request.user
    team = discovery.decorate(get_object_or_404(discovery.teams(), slug=slug), user)
    captain = team.captain_id == user.pk
    tabs = [("overview", "Overview"), ("roster", "Roster"), ("events", "Tournaments"),
            ("trophies", "Achievements"), ("recruit", "Recruitment"), ("activity", "Activity")]
    if captain:
        tabs.append(("manage", "Management"))
    tab = request.GET.get("tab", "overview")
    if tab not in dict(tabs):
        tab = "overview"
    pending = team.requests.filter(status="pending").select_related("user", "team__game")
    team.saved = user.is_authenticated and team.saved_by.filter(pk=user.pk).exists()
    personal = pending.filter(user_id=user.pk).first()
    context = {"team": team, "roles": list(team.game.roles.all()), "personal_list": [personal],
               "game": team.game, "tab": tab, "tabs": tabs, "captain": captain,
               "member": team.mine, "locked": team.frozen, "next_entry": discovery.upcoming(team).first(),
               "personal": personal,
               "waiting": pending.filter(kind="join").count() if captain else 0}
    if tab == "overview":
        context["chemistry"] = community.chemistry(team)
    entries = team.registrations.exclude(tournament__status="draft").select_related(
        "tournament__game", "tournament__game_mode").order_by("-tournament__start_date")
    accepted = entries.filter(status="accepted")
    context["played"] = accepted.filter(tournament__status__in=["ongoing", "completed"]).count()
    if tab == "trophies":
        context["titles"] = team.titles.filter(status="completed")
        context["badges"] = [
            ("trophy", "First championship", team.wins >= 1, "Win a tournament"),
            ("controller", "First competition", context["played"] >= 1, "Enter a started tournament"),
            ("people", "Full squad", team.size == team.capacity or team.activity.filter(
                message="Full squad reached.").exists(), "Fill every seat"),
            ("award", "Triple champion", team.wins >= 3, "Win three tournaments"),
            ("gem", "Veteran team", accepted.filter(tournament__status="completed").count() >= 5,
             "Finish five tournaments")]
    if tab == "activity":
        history = team.activity.all()
        context["page"] = discovery.page(request, history if team.mine else history.filter(private=False), 15)
    if tab == "recruit" and captain:
        context["requests"] = pending
        if not team.frozen and team.vacancies > 0:
            context.update(discovery.agents(request, team))
    if tab in ("events", "overview", "manage"):
        rows = entries if captain else accepted
        if team.mine:
            rows = rows.prefetch_related(Prefetch("ready_checks__answers",
                queryset=Attendance.objects.select_related("player").order_by("pk")))
        if tab != "events":
            rows = rows.filter(status="accepted", tournament__status__in=["open","closed","ongoing"]
                               ).order_by("tournament__start_date")[:3]
        context["entries"] = list(rows)
        if team.mine:
            for entry in context["entries"]:
                readiness.attendance(entry, user)
        if captain:
            context["page"] = discovery.page(request, readiness.opportunities(team), 4 if tab == "events" else 1)
            for event in context["page"].object_list:
                readiness.assess(event, team)
    return render(request, "teams/detail.html", context)


@login_required
@transaction.atomic
def edit(request, slug=None):
    team = get_object_or_404(Team.objects.select_for_update(), slug=slug, captain=request.user) if slug else None
    game = Game.objects.filter(slug=request.GET.get("game"), is_active=True).first()
    form = TeamForm(request.POST if request.method == "POST" else None, request.FILES or None,
                    instance=team, initial={} if team else {"game": game})
    if request.method == "POST" and form.is_valid():
        with transaction.atomic():
            obj = form.save(commit=False)
            obj.captain = request.user
            obj.save()
            form.save_m2m()
            form.save_schedule()
            obj.activity.create(message="Team settings updated." if team else "Team founded.")
            if not team:
                obj.members.add(request.user)
        messages.success(request, "Team saved.")
        return redirect(obj)
    return render(request, "teams/editor.html", {"form": form, "team": team,
                  "title": "Edit team" if team else "Create team",
                  "devices": {str(g.pk): g.devices for g in form.fields["game"].queryset}})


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
    target = request.POST.get("next", "")
    if target.startswith(reverse("teams:list")) and url_has_allowed_host_and_scheme(target, allowed_hosts=set()):
        return redirect(target)
    if request.POST.get("source") == "inbox":
        return redirect(reverse("teams:list", query={"scope": "requests"}))
    return redirect(team)


@login_required
@transaction.atomic
def delete(request, slug):
    team = get_object_or_404(Team.objects.select_for_update(), slug=slug, captain=request.user)
    if request.method == "POST":
        try:
            team.delete()
        except ProtectedError:
            messages.error(request, "Teams with competition history cannot be deleted.")
            return redirect(team)
        messages.success(request, "Team deleted.")
        return redirect("teams:list")
    return render(request, "arena/delete.html", {"object": team})
