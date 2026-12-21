from collections import Counter
from datetime import timedelta

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.contrib.auth.models import AnonymousUser
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.matches.services.performance import performance
from apps.tournaments.results import player_record
from apps.games.hub import compatibility
from apps.dashboard.services.platform import get_support_email
from apps.games.models import Game, PlayerGameProfile
from .discovery import page, teams
from .models import PlayerCard


def cards():
    played = Q(user__appearances__entry__status="accepted",
               user__appearances__entry__tournament__is_suspended=False,
               user__appearances__entry__tournament__status__in=["ongoing", "completed"])
    won = Q(user__appearances__entry__tournament__status="completed",
            user__appearances__entry__tournament__winner=F("user__appearances__entry__team"))
    return PlayerCard.objects.filter(user__is_active=True).select_related("user__profile").annotate(
        games_played=Count("user__appearances", filter=played, distinct=True),
        wins=Count("user__appearances", filter=played & won, distinct=True)
    ).prefetch_related("user__teammembership_set__team__game", "user__teammembership_set__role",
                       "user__game_profiles__game", "user__game_profiles__roles",
                       "user__game_profiles__preferred_mode").order_by("-wins", "user__username")


def directory(request):
    listing = cards().filter(public=True).exclude(user__groups__name__in=["Organizers", "Moderator"])
    query = request.GET.get("q", "").strip()[:70]
    slug = request.GET.get("game", "")
    if request.GET.get("watching") and request.user.is_authenticated:
        listing = listing.filter(watchers=request.user)
    if query:
        listing = listing.filter(Q(user__username__icontains=query) | Q(user__profile__gaming_name__icontains=query))
    if slug:
        listing = listing.filter(user__game_profiles__game__slug=slug)
    return render(request, "teams/community.html", {
        "page": page(request, listing, 12), "games": Game.objects.filter(is_active=True),
        "title": "Players", "query": query, "selected": slug,
    })


@login_required
@require_POST
def visibility(request):
    if request.user.competition_staff:
        raise PermissionDenied
    card, _ = PlayerCard.objects.get_or_create(user=request.user)
    card.public = request.POST.get("publish") == "yes"
    card.save(update_fields=["public"])
    messages.success(request, "Player card published." if card.public else "Player card hidden.")
    return redirect(card if card.public else "teams:community")


@login_required
@require_POST
@transaction.atomic
def customize(request):
    card = get_object_or_404(PlayerCard.objects.select_for_update(), user=request.user)
    picks = request.POST.getlist("pins")
    status = request.POST.get("availability", "")
    allowed = request.user.appearances.filter(entry__status="accepted", entry__placement__in=[1,2,3],
        entry__tournament__status="completed").values_list("entry__tournament_id", flat=True)
    if len(picks) > 3 or not set(picks).issubset(set(map(str, allowed))) or status not in dict(
            PlayerCard._meta.get_field("availability").choices) and status:
        messages.error(request, "Choose up to three of your own podium finishes.")
    else:
        card.pinned.set(picks)
        card.availability = status
        card.save(update_fields=["availability"])
        messages.success(request, "Player card updated.")
    return redirect(card.get_absolute_url() + "?tab=badges")


def decorate(card, viewer):
    player = card.user
    card.roster = list(player.teammembership_set.all())
    card.games = list(player.game_profiles.all())
    card.leader = any(m.team.captain_id == player.pk for m in card.roster)
    card.open_profiles = [p for p in card.games if p.looking] if viewer.is_authenticated else []
    card.identity = player.profile.gaming_name if hasattr(player, "profile") else ""
    return card


def player(request, username):
    if username.startswith("arena_") and not PlayerCard.objects.filter(user__username=username).exists():
        former = PlayerCard.objects.select_related("user").filter(
            previous_handle=username, public=True, user__is_active=True).first()
        if former:
            return redirect(former)
    preview = request.user.is_authenticated and username == request.user.username and request.GET.get("preview") == "1"
    viewer = AnonymousUser() if preview else request.user
    pool = cards() if preview else cards().filter(public=True)
    card = decorate(get_object_or_404(pool, user__username=username), viewer)
    person = card.user
    appearances = person.appearances.filter(entry__status="accepted", entry__tournament__is_suspended=False,
        entry__tournament__status__in=["completed", "ongoing"]).select_related(
            "entry__tournament", "entry__team").order_by("-entry__tournament__start_date")
    appearances = list(appearances.annotate(lineup_size=Count("entry__lineup")))
    record = player_record(appearances)
    tabs = [("overview", "Overview"), ("games", "Games"), ("teams", "Teams"), ("events", "Tournaments"),
            ("badges", "Trophy cabinet"), ("activity", "Career timeline")]
    tab = request.GET.get("tab", "overview")
    if tab not in dict(tabs):
        tab = "overview"
    badges = [
        ("award-fill", "Podium regular", record["podiums"] >= 5),
        ("award", "Finalist", record["silver"] > 0),
        ("trophy-fill", "Dynasty", card.wins >= 5),
        ("stars", "Tournament veteran", card.games_played >= 10),
        ("flag-fill", "Competition captain", any(a.captain for a in appearances)),
        ("joystick", "Multi-sport", len({a.entry.tournament.game_id for a in appearances}) >= 3),
        ("trophy", "Champion", card.wins > 0),
        ("star", "Team captain", card.leader or person.career.filter(action="captain").exists()),
        ("controller", "Multi-game player", len(card.games) >= 3),
        ("flag", "First competition", card.games_played > 0),
        ("shield", "Loyal member", any(m.joined_at <= timezone.now()-timedelta(days=90) for m in card.roster)),
        ("award", "Triple champion", card.wins >= 3),
        ("people", "Team builder", person.led_teams.filter(activity__message="Full squad reached.").exists()),
    ]
    timeline = [(m.joined_at, "Joined", m.team.name) for m in card.roster]
    for event in person.career.all() if tab == "activity" else []:
        timeline.append((event.happened, event.get_action_display(), event.team_name))
        if event.action == "left" and event.joined:
            timeline.append((event.joined, "Joined", event.team_name))
    if tab == "activity":
        for seat in appearances:
            event = seat.entry.tournament
            timeline.append((event.start_date, "Won" if event.winner_id == seat.entry.team_id else "Played", event.title))
    trophies = [a.entry for a in appearances if a.entry.placement in (1, 2, 3) and a.entry.tournament.status == "completed"]
    pinned = set(card.pinned.values_list("pk", flat=True))
    featured = [e for e in trophies if e.tournament_id in pinned]
    return render(request, "teams/player.html", {
        "performance": performance(person) if tab == "overview" else None,
        "preview": preview, "viewer": viewer, "pinned": pinned, "trophies": trophies,
        "featured": featured or trophies[:3], "statuses": PlayerCard._meta.get_field("availability").choices,
        "title": card.identity or username, "card": card, "person": person, "tabs": tabs, "tab": tab,
        "watching": request.user.is_authenticated and card.watchers.filter(pk=request.user.pk).exists(),
        "record": record, "badges": badges, "timeline": sorted(timeline, reverse=True), "entries": appearances,
        "favorites": person.saved_games.filter(is_active=True) if person == viewer or card.demo_index else [],
        "cover": card.games[0].game if card.games else None,
        "support_email": get_support_email(),
    })


@login_required
def compare(request):
    pool = cards().filter(public=True)
    choices = request.GET.getlist("player")
    picks = [decorate(card, request.user) for card in pool.filter(user__username__in=choices[:2])]
    led = teams().filter(captain=request.user, vacancies__gt=0, frozen=False, game__is_active=True)
    team = led.filter(slug=request.GET.get("team")).first() if request.GET.get("team") else led.first()
    if team:
        excluded = {m.user_id for m in team.roster.all()}
        for card in picks:
            profile = next((p for p in card.open_profiles if p.game_id == team.game_id), None)
            if profile and card.user_id not in excluded:
                card.candidate = profile
                card.score, card.reasons = compatibility(profile, team)
                card.eligible = not profile.preferred_mode_id or profile.preferred_mode.team_size == team.capacity
    return render(request, "teams/compare.html", {
        "title": "Compare players", "picks": picks, "choices": choices[:2], "teams": led, "target": team,
        "options": PlayerCard.objects.filter(public=True, user__is_active=True).select_related(
            "user__profile").order_by("user__username"),
    })


def chemistry(team):
    """Only aggregate data explicitly shared by players. No performance prediction."""
    roster = team.lineup
    profiles = list(PlayerGameProfile.objects.filter(Q(looking=True) | Q(user__player_card__demo_index__isnull=False),
        game=team.game, user_id__in=[m.user_id for m in roster]))
    checks = [("Roster filled", min(100, round(100 * len(roster) / team.capacity)))]
    assigned = {m.role_id for m in roster if m.role_id}
    needed = {r.pk for r in team.wanted_roles.all()}
    if needed:
        checks.append(("Requested roles covered", round(100 * len(needed & assigned) / len(needed))))
    elif roster:
        checks.append(("Roles assigned", round(100 * sum(bool(m.role_id) for m in roster) / len(roster))))
    if len(profiles) == len(roster) and len(profiles) >= 2:
        for key, label in [("language", "Shared language"), ("platform", "Same device"),
                           ("availability", "Same practice window")]:
            counts = Counter(getattr(p, key).strip().casefold() for p in profiles)
            checks.append((label, round(100 * max(counts.values()) / len(profiles))))
    return checks


@login_required
@require_POST
def watch(request, username):
    card = get_object_or_404(PlayerCard, public=True, user__username=username, user__is_active=True)
    if card.user_id != request.user.pk:
        if request.POST.get("watch") == "yes":
            card.watchers.add(request.user)
        else:
            card.watchers.remove(request.user)
    return redirect(card)


def comparison_details(ids):
    details = teams().filter(pk__in=ids).annotate(played=Count(
        "registrations", distinct=True, filter=Q(
            registrations__status="accepted", registrations__tournament__status="completed")))
    for team in details:
        team.metrics = [("Titles", team.wins), ("Completed events", team.played),
                        ("Roster size", team.size), ("Vacancies", max(team.vacancies, 0)),
                        ("Weekly sessions", len(team.schedule.all()))]
    return {team.pk: team for team in details}


def compare_teams(request):
    from apps.games.hub import comparison
    from .models import Team

    options = list(Team.objects.filter(game__is_active=True).only("name", "slug").order_by("game__name", "name"))
    return render(request, "arena/comparison.html", comparison(request, options, "Teams", comparison_details))
