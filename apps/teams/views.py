from django import forms
from django.db.models import Q
from django.utils import timezone
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Prefetch
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.matches.services.performance import performance
from apps.games.models import Game
from apps.moderation.models import TeamBan
from apps.moderation.services import active_team_ban
from apps.dashboard.services.platform import get_support_email
from apps.tournaments.results import award_totals
from . import community, discovery, readiness, services
from .forms import TeamForm
from .models import Attendance, Friendly, Team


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
    if team.mine:
        tabs.append(("friendlies", "Friendlies"))
    if captain:
        tabs.append(("manage", "Captain dashboard"))
    tab = request.GET.get("tab", "overview")
    if tab not in dict(tabs):
        tab = "overview"
    pending = team.requests.filter(status="pending").select_related("user__profile", "user__player_card", "team__game")
    team.saved = user.is_authenticated and team.saved_by.filter(pk=user.pk).exists()
    personal = pending.filter(user_id=user.pk).first()
    context = {"team": team, "roles": list(team.game.roles.filter(is_active=True)), "personal_list": [personal],
               "game": team.game, "tab": tab, "tabs": tabs, "captain": captain,
               "support_email": get_support_email(),
               "member": team.mine, "protected": set(services.active_entries(team).values_list("lineup__player_id", flat=True)), "locked": team.frozen, "next_entry": discovery.upcoming(team).first(),
               "personal": personal,
               "waiting": pending.filter(kind="join").count() if captain else 0}
    if tab in ("friendlies", "manage"):
        upcoming = Friendly.objects.filter(Q(host=team) | Q(guest=team), starts__gt=timezone.now(),
            status__in=["pending", "accepted"]).select_related("host", "guest")
        context.update(friendlies=upcoming, invites=upcoming.filter(guest=team, status="pending").count(),
                       rivals=opponents(team) if captain else [])
    if tab == "overview":
        context["chemistry"] = community.chemistry(team)
    entries = team.registrations.exclude(tournament__status="draft").select_related(
        "tournament__game", "tournament__game_mode").order_by("-tournament__start_date")
    accepted = entries.filter(status="accepted")
    context["played"] = accepted.filter(tournament__status__in=["ongoing", "completed"]).count()
    if tab == "trophies":
        context["results"] = list(accepted.filter(tournament__status="completed", placement__isnull=False))
        context["record"] = award_totals(context["results"])
        context["titles"] = team.titles.filter(status="completed")
        context["badges"] = [
            ("trophy", "First championship", team.wins >= 1, "Win a tournament"),
            ("controller", "First competition", context["played"] >= 1, "Enter a started tournament"),
            ("people", "Full squad", team.size >= team.capacity or team.activity.filter(
                message="Full squad reached.").exists(), "Fill every seat"),
            ("award", "Triple champion", team.wins >= 3, "Win three tournaments"),
            ("gem", "Veteran team", accepted.filter(tournament__status="completed").count() >= 5,
             "Finish five tournaments")]
    if tab == "manage":
        checks = [
            ("Starting lineup", team.size >= team.capacity, "?tab=recruit"),
            ("Role coverage", not roles_missing(team), "#roster"),
        ]
        upcoming_entry = context["next_entry"]
        if upcoming_entry:
            from apps.tournaments.services import clashes
            event = upcoming_entry.tournament
            players = upcoming_entry.lineup.values_list("player_id", flat=True)
            checks.append(("No schedule conflict", not clashes(event, team, players).exists(), "?tab=events"))
            if event.check_in_start:
                checks.append(("Check-in", bool(upcoming_entry.checked_in_at), event.get_absolute_url() + "#entry"))
        context.update(readiness_checks=checks, readiness_score=round(100 * sum(ok for _, ok, _ in checks) / len(checks)))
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
                queryset=Attendance.objects.select_related("player__profile", "player__player_card").order_by("pk")))
        if tab != "events":
            rows = rows.filter(status="accepted", tournament__status__in=["open","closed","ongoing"]
                               ).order_by("tournament__start_date")[:3]
        context["entries"] = list(rows)
        if team.mine:
            passes = set(user.appearances.filter(entry__in=context["entries"]).values_list("entry_id", flat=True))
            for entry in context["entries"]:
                entry.has_pass = entry.pk in passes and entry.status == "accepted"
                readiness.attendance(entry, user)
        if captain:
            context["page"] = discovery.page(request, readiness.opportunities(team), 4 if tab == "events" else 1)
            for event in context["page"].object_list:
                readiness.assess(event, team)
    if tab == "overview":
        context["performance"] = performance(team, team=True)
    return render(request, "teams/detail.html", context)


@login_required
@transaction.atomic
def edit(request, slug=None):
    if request.user.competition_staff:
        raise PermissionDenied
    team = get_object_or_404(Team.objects.select_for_update(), slug=slug, captain=request.user) if slug else None
    if team and active_team_ban(team):
        messages.error(request, "This team is suspended.")
        return redirect(team)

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
def delete(request, slug):
    team = get_object_or_404(
        Team,
        slug=slug,
        captain=request.user,
    )
    messages.info(
        request,
        "Teams are preserved for historical purposes. "
        "Contact GameArena support to disband this team.",
    )
    return redirect(team)


def opponents(team):
    banned_teams = TeamBan.objects.active().values("team_id")
    teams = Team.objects.filter(
        game=team.game,
        game__is_active=True,
    ).exclude(
        captain_id=team.captain_id,
    ).exclude(
        pk__in=banned_teams,
    ).select_related(
        "game",
        "game_mode",
    )

    return [
        rival for rival in teams
        if rival.capacity == team.capacity
    ]


@login_required
@require_POST
@transaction.atomic
def friendly(request, slug):
    if request.user.competition_staff and request.POST.get("action") not in {"decline", "cancel"}:
        raise PermissionDenied
    team = get_object_or_404(Team.objects.select_for_update(), slug=slug, captain=request.user)
    if active_team_ban(team):
        messages.error(request, "This team is suspended.")
        return redirect(team)

    action = request.POST.get("action")
    target = team.get_absolute_url() + "?tab=friendlies"
    if action == "send":
        guest = next((r for r in opponents(team) if r.slug == request.POST.get("guest")), None)
        try:
            starts = forms.DateTimeField().clean(request.POST.get("starts"))
        except ValidationError:
            starts = None
        if not guest or not starts or starts <= timezone.now():
            messages.error(request, "Choose a compatible rival and a future time.")
            return redirect(target)
        if Friendly.objects.filter(host__in=[team, guest], guest__in=[team, guest],
                starts=starts, status__in=["accepted", "pending"]).exists():
            messages.error(request, "This challenge already exists.")
            return redirect(target)
        from apps.notifications.services.events import notify_team
        challenge = Friendly.objects.create(host=team, guest=guest, starts=starts)
        notify_team(guest.captain, guest, "Friendly challenge", f"{team} vs {guest} · {timezone.localtime(starts):%d %b, %H:%M} Riyadh",
                    topic="friendly", action_kind="friendly", reference=challenge.pk,
                    expires_at=starts, tab="?tab=friendlies", priority="important")
        messages.success(request, "Challenge sent.")
    else:
        pk = request.POST.get("id", "")
        row = None
        if pk.isascii() and pk.isdigit() and len(pk) <= 18:
            row = Friendly.objects.select_for_update().filter(
                Q(host=team) | Q(guest=team), pk=pk, starts__gt=timezone.now(),
                status__in=["pending", "accepted"],
            ).first()
        if row is None:
            messages.error(request, "This friendly is no longer available. Refresh the schedule and try again.")
            return redirect(target)
        if action == "cancel" and (row.host_id == team.pk or row.status == "accepted"):
            row.status = "cancelled"
        elif row.guest_id == team.pk and row.status == "pending" and action in ("accept", "decline"):
            if action == "accept":
                sides = [row.host_id, row.guest_id]
                busy = Friendly.objects.filter(Q(host_id__in=sides) | Q(guest_id__in=sides),
                                               starts=row.starts, status="accepted")
                if busy.exists() or row.host not in opponents(team):
                    messages.error(request, "Teams are no longer compatible or have another friendly at that time.")
                    return redirect(target)
            row.status = "accepted" if action == "accept" else "declined"
        else:
            messages.error(request, "This response is unavailable.")
            return redirect(target)
        row.save(update_fields=["status"])
        from apps.notifications.services.events import notify_team
        rival = row.host if row.guest_id == team.pk else row.guest
        notify_team(rival.captain, rival, "Friendly update", f"{team} · {row.get_status_display()}",
                    topic="friendly", tab="?tab=friendlies")
        messages.success(request, f"Friendly challenge {row.get_status_display().lower()}.")
    return redirect(target)


def roles_missing(team):
    assigned = {m.role_id for m in team.lineup if m.role_id}
    return {r.pk for r in team.wanted_roles.all()} - assigned
