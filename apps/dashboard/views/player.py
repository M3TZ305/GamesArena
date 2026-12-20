from django.contrib.auth.decorators import login_required
from django.shortcuts import render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from apps.notifications.services.in_app import get_notifications

from django.db.models import OuterRef, Q, Subquery
from django.urls import reverse
from django.utils import timezone
from apps.tournaments.models import Contest, TournamentPrize
from apps.teams.models import TeamRequest
from ..permissions import dashboard_role_required
from ..services.statistics import confirmed_entries, get_player_statistics
from ..services.reports import recent_reports
from ..services.workspace import metric


@never_cache
@login_required
@require_GET
@dashboard_role_required("player")
def overview(request):
    user = request.user
    now = timezone.now()
    stats = get_player_statistics(user, now)
    entries = confirmed_entries(user).select_related("tournament__game", "team")
    scheduled = entries.filter(tournament__status__in=["open", "closed"]).order_by("tournament__start_date")
    prizes = TournamentPrize.objects.filter(tournament_id=OuterRef("tournament_id"), place=OuterRef("placement"))
    results = entries.filter(tournament__status="completed", placement__isnull=False).annotate(
        team_prize=Subquery(prizes.values("amount")[:1])
    ).order_by("-tournament__start_date", "-pk")
    matches = Contest.objects.filter(
        Q(left__in=entries) | Q(right__in=entries)
    ).select_related("tournament", "left__team", "right__team")
    active = entries.filter(tournament__status="ongoing").order_by("tournament__start_date")
    requests = TeamRequest.objects.filter(
        Q(user=user, kind="invite") | Q(team__captain=user, kind="join"),
        status="pending",
    ).select_related("team", "user")

    my_teams = list(user.teams.select_related("game"))
    saved_games = list(user.saved_games.filter(is_active=True))
    saved_teams = list(user.saved_teams.all())
    saved_events = list(user.saved_events.exclude(tournament__status="draft").select_related("tournament"))
    stats.update(teams=len(my_teams), saved_games=len(saved_games), saved_teams=len(saved_teams),
                 saved_tournaments=len(saved_events))
    onboarding = []
    if not stats["entries"]:
        profile = getattr(user, "profile", None)
        onboarding = [
            ("Set your gaming name", bool(profile and profile.gaming_name), reverse("accounts:profile", query={"edit": "gaming"})),
            ("Choose a game", bool(stats["saved_games"] or user.game_profiles.exists()), reverse("games:list")),
            ("Join or create a team", bool(stats["teams"]), reverse("teams:list")),
            ("Join a tournament lineup", bool(stats["entries"]), reverse("tournaments:list")),
        ]
    notifications = get_notifications(
        request.user
    )[:5]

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
            "saved_teams": saved_teams,
            "saved_events": saved_events,
            "recent_matches": matches.filter(reviewer__isnull=False).order_by("-tournament__start_date", "-pk")[:6] if stats["entries"] else [],
            "cards": [
                metric("My teams", stats["teams"], "people", "#my-teams", "Current memberships"),
                metric("Active tournaments", stats["active_tournaments"], "broadcast", "#my-events", "On the lineup", "green"),
                metric("Upcoming tournaments", stats["upcoming_tournaments"], "calendar3", "#my-events", "Confirmed entries", "blue"),
                metric("Invitations", stats["pending_invitations"], "envelope", "#my-teams", "Awaiting response", "gold"),
            ],
            "next_match": matches.filter(tournament__status="ongoing", reviewer=None).order_by("tournament__start_date", "-stage", "slot").first() if stats["active_tournaments"] else None,
            "upcoming": scheduled.filter(tournament__start_date__gte=now) if stats["upcoming_tournaments"] else [],
            "awaiting": scheduled.filter(tournament__start_date__lt=now) if stats["awaiting_start"] else [],
            "hosted": user.events.exclude(status="draft").filter(is_suspended=False).select_related(
                "game", "game_mode").order_by("-start_date"),
            "results": results if stats["finished"] else [],
            "requests": requests.order_by("-created_at")[:6] if stats["pending_invitations"] or stats["pending_join_requests"] else [],
            "active_entries": active if stats["active_tournaments"] else [],
            "my_teams": my_teams,
            "recent_notifications": notifications,
        },
    )
