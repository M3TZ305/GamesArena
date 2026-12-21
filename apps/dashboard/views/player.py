from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.shortcuts import render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from apps.matches.services.performance import performance
from apps.notifications.services.in_app import get_notifications
from apps.teams.models import TeamRequest
from apps.tournaments.models import Contest, Tournament
from apps.tournaments.results import player_record
from ..permissions import dashboard_role_required
from ..services.reports import recent_reports
from ..services.statistics import confirmed_entries, get_player_statistics
from ..services.workspace import metric


@never_cache
@login_required
@require_GET
@dashboard_role_required("player")
def overview(request):
    user = request.user
    now = timezone.now()
    stats = get_player_statistics(user, now)
    career = performance(user) if stats["entries"] else None
    entries = confirmed_entries(user).select_related("tournament__game", "tournament__game_mode", "team")
    scheduled = entries.filter(tournament__status__in=["open", "closed"]).order_by("tournament__start_date")
    seats = list(user.appearances.filter(
        entry__in=entries, entry__tournament__status="completed"
    ).select_related("entry__team", "entry__tournament__game", "entry__tournament__game_mode").annotate(
        lineup_size=Count("entry__lineup")
    ).order_by("-entry__tournament__start_date", "-entry_id")) if stats["finished"] else []
    record = player_record(seats)
    results = [seat.entry for seat in seats if seat.entry.placement]
    matches = Contest.objects.filter(
        Q(left__in=entries) | Q(right__in=entries)
    ).select_related("tournament__game", "tournament__game_mode", "left__team", "right__team")
    active = entries.filter(tournament__status="ongoing").order_by("tournament__start_date")
    requests = TeamRequest.objects.filter(
        Q(user=user, kind="invite") | Q(team__captain=user, kind="join"),
        status="pending",
    ).select_related("team", "user__profile", "user__player_card")

    my_teams = list(user.teams.select_related("game"))
    saved_games = list(user.saved_games.filter(is_active=True))
    games = {game.pk for game in saved_games} | {team.game_id for team in my_teams}
    games.update(user.game_profiles.values_list("game_id", flat=True))
    suggestions = Tournament.objects.filter(
        status="open", is_suspended=False, game__is_active=True,
        registration_start__lte=now, registration_end__gt=now,
    ).exclude(pk__in=entries.values("tournament_id")).select_related("game", "game_mode")
    if games:
        suggestions = suggestions.filter(game_id__in=games)
    saved_teams = list(user.saved_teams.all())
    saved_events = list(user.saved_events.exclude(tournament__status="draft").select_related("tournament"))
    stats.update(teams=len(my_teams), saved_games=len(saved_games), saved_teams=len(saved_teams),
                 saved_tournaments=len(saved_events))
    onboarding = []
    if not (stats["finished"] or stats["active_tournaments"] or stats["upcoming_tournaments"] or stats["awaiting_start"]):
        profile = getattr(user, "profile", None)
        onboarding = [
            ("Set your gaming name", bool(profile and profile.gaming_name), reverse("accounts:profile", query={"edit": "gaming"})),
            ("Choose a game", bool(stats["saved_games"] or user.game_profiles.exists()), reverse("games:list")),
            ("Join or create a team", bool(stats["teams"]), reverse("teams:list")),
            ("Join a tournament lineup", bool(stats["entries"]), reverse("tournaments:list")),
        ]
    notifications = get_notifications(user)[:5]

    return render(
        request,
        "dashboard/player/overview.html",
        {
            "dashboard_role": "player",
            "active_page": "player",
            "page_title": "Player Overview",
            "reports": recent_reports(user)[:5],
            "stats": stats, "progress": stats, "onboarding": onboarding,
            "completed_steps": sum(done for _, done, _ in onboarding),
            "saved_games": saved_games,
            "suggestions": suggestions.order_by("registration_end", "pk")[:3],
            "saved_teams": saved_teams,
            "saved_events": saved_events,
            "performance": career,
            "recent_matches": career["form"] if career else [],
            "cards": [
                metric("My teams", stats["teams"], "people", "#my-teams", "Current memberships"),
                metric("Active tournaments", stats["active_tournaments"], "broadcast", "#my-events", "On the lineup", "green"),
                metric("Upcoming tournaments", stats["upcoming_tournaments"], "calendar3", "#my-events", "Confirmed entries", "blue"),
                metric("Awaiting start", stats["awaiting_start"], "clock", "#my-events", "Past scheduled start", "gold")
                if stats["awaiting_start"] else metric("Invitations", stats["pending_invitations"], "envelope", "#my-teams", "Awaiting response", "gold"),
            ],
            "next_match": matches.filter(tournament__status="ongoing", reviewer=None).order_by("tournament__start_date", "-stage", "slot").first() if stats["active_tournaments"] else None,
            "upcoming": scheduled.filter(tournament__start_date__gte=now) if stats["upcoming_tournaments"] else [],
            "awaiting": scheduled.filter(tournament__start_date__lt=now) if stats["awaiting_start"] else [],
            "hosted": user.events.exclude(status="draft").filter(is_suspended=False).select_related(
                "game", "game_mode").order_by("-start_date"),
            "results": results, "record": record,
            "requests": requests.order_by("-created_at")[:6] if stats["pending_invitations"] or stats["pending_join_requests"] else [],
            "active_entries": active if stats["active_tournaments"] else [],
            "my_teams": my_teams,
            "recent_notifications": notifications,
        },
    )
