from django.contrib.auth import get_user_model
from django.db.models import Case, Count, F, Prefetch, Q, Sum, When, Window
from django.db.models.functions import RowNumber
from django.utils import timezone

from apps.games.hub import compatibility
from apps.games.models import Game
from apps.matches.services.leaderboard import get_homepage_leaderboard
from apps.moderation.models import TeamBan, UserBan
from apps.teams.discovery import decorate, teams as team_collection
from apps.teams.models import Friendly, Team
from apps.tournaments.models import Contest, Tournament, TournamentPrize, TournamentRegistration
from apps.tournaments.results import rounds

User = get_user_model()


def get_public_tournaments():
    return Tournament.objects.filter(
        status__in=[
            Tournament.Status.OPEN,
            Tournament.Status.CLOSED,
            Tournament.Status.ONGOING,
            Tournament.Status.COMPLETED,
        ]
    )


def get_community_counts():
    players = (
        User.objects.filter(
            is_active=True,
            is_superuser=False,
            groups__name="Player",
        )
        .exclude(groups__name="Administrator")
        .exclude(
            pk__in=UserBan.objects.active().values("user_id")
        )
        .distinct()
        .count()
    )

    teams = (
        Team.objects.filter(game__is_active=True)
        .exclude(
            pk__in=TeamBan.objects.active().values("team_id")
        )
        .count()
    )

    return players, teams


def visible_tournaments():
    return get_public_tournaments().filter(game__is_active=True, is_suspended=False)


def get_platform_statistics():
    players, teams = get_community_counts()
    totals = visible_tournaments().aggregate(
        live=Count("pk", filter=Q(status="ongoing")), pool=Sum("prize_pool", default=0)
    )

    return [
        {
            "label": "Registered Players",
            "value": players,
            "icon": "bi-people",
        },
        {
            "label": "Active Teams",
            "value": teams,
            "icon": "bi-person-workspace",
        },
        {
            "label": "Live Tournaments",
            "value": totals["live"],
            "icon": "bi-broadcast",
        },
        {
            "label": "Total Prize Pool",
            "value": totals["pool"],
            "currency": True,
            "icon": "bi-trophy",
        },
    ]


def get_featured_games():
    now = timezone.now()

    return (
        Game.objects.filter(is_active=True)
        .annotate(
            active_tournament_count=Count(
                "tournaments",
                filter=(
                    Q(tournaments__is_suspended=False)
                    & (
                        Q(
                            tournaments__status=Tournament.Status.ONGOING
                        )
                        | Q(
                            tournaments__status__in=[
                                Tournament.Status.OPEN,
                                Tournament.Status.CLOSED,
                            ],
                            tournaments__start_date__gte=now,
                        )
                    )
                ),
                distinct=True,
            )
        )
        .prefetch_related("modes").order_by("-active_tournament_count", "name")[:8]
    )


def _homepage_tournaments():
    return (
        get_public_tournaments()
        .filter(is_suspended=False, game__is_active=True)
        .select_related("game", "game_mode")
        .annotate(
            filled_count=Count(
                "registrations",
                filter=Q(
                    registrations__status=TournamentRegistration.Status.ACCEPTED
                ),
                distinct=True,
            )
        )
    )


def _active_events():
    return Q(status=Tournament.Status.ONGOING) | Q(
        status__in=[Tournament.Status.OPEN, Tournament.Status.CLOSED],
        start_date__gte=timezone.now(),
    )


def get_active_tournaments():
    return _homepage_tournaments().filter(_active_events())


def get_hero_tournaments(events=None):
    # Rank IDs first so we only load artwork and registration counts for the winners.
    completed = Q(status=Tournament.Status.COMPLETED)
    priority = Case(When(status=Tournament.Status.ONGOING, then=0), When(completed, then=2), default=1)
    ordering = [priority.asc(), Case(When(completed, then="start_date")).desc(),
                F("featured").desc(), F("start_date").asc(), F("pk").asc()]
    picks = (
        Tournament.objects.filter(_active_events() | completed, is_suspended=False, game__is_active=True)
        .annotate(position=Window(RowNumber(), partition_by=[F("game_id")], order_by=ordering))
        .filter(position=1).order_by().values("pk")
    )
    if events is None:
        events = _homepage_tournaments()
    return events.filter(pk__in=picks).order_by(*ordering)


def get_recruiting_queryset(user):
    queryset = (
        team_collection()
        .filter(
            game__is_active=True,
            is_recruiting=True,
            captain__is_active=True,
            vacancies__gt=0,
            frozen=False,
        )
        .exclude(
            pk__in=TeamBan.objects.active().values("team_id")
        )
        .exclude(
            captain_id__in=UserBan.objects.active().values("user_id")
        )
    )

    if user.is_authenticated:
        queryset = queryset.exclude(
            pk__in=user.teams.values("pk")
        )

    return queryset


def get_recruiting_teams(user, exclude=()):
    return get_recruiting_queryset(user).exclude(pk__in=exclude).order_by(
        "-created_at",
        "-pk",
    )[:3]


def get_recommendations(user):
    if (
        not user.is_authenticated
        or not user.is_active
        or user.is_superuser
        or user.groups.filter(name="Administrator").exists()
        or not user.groups.filter(name="Player").exists()
    ):
        return None

    profiles = {
        profile.game_id: profile
        for profile in user.game_profiles.filter(
            game__is_active=True,
        )
        .select_related("preferred_mode")
        .prefetch_related("roles")
    }

    saved_games = set(
        user.saved_games.filter(
            is_active=True,
        ).values_list("pk", flat=True)
    )

    team_games = set(
        user.teams.filter(
            game__is_active=True,
        ).values_list("game_id", flat=True)
    )

    preferred_games = (
        set(profiles)
        | saved_games
        | team_games
    )

    if not preferred_games:
        return {
            "has_interests": False,
            "events": [],
            "teams": [],
        }

    existing_entries = (
        TournamentRegistration.objects.filter(
            Q(lineup__player=user)
            | Q(team__members=user),
            status__in=["pending", "accepted", "waitlist"],
        )
        .values("tournament_id")
    )

    recommended_events = list(
        get_active_tournaments()
        .filter(
            game_id__in=preferred_games,
            status=Tournament.Status.OPEN,
            registration_start__lte=timezone.now(),
            registration_end__gt=timezone.now(),
            filled_count__lt=F("max_teams"),
        )
        .exclude(pk__in=existing_entries)
        .order_by("start_date", "pk")[:3]
    )

    # Limit homepage matching to recent eligible teams.
    candidates = (
        get_recruiting_queryset(user)
        .filter(game_id__in=preferred_games)
        .order_by("-created_at", "-pk")[:30]
    )

    recommended_teams = []

    for team in candidates:
        team.home_fit = None
        profile = profiles.get(team.game_id)

        if profile:
            score, reasons = compatibility(profile, team)

            if score == 0:
                continue

            team.home_fit = score
            team.home_fit_reasons = reasons

        recommended_teams.append(team)

    recommended_teams.sort(
        key=lambda team: (
            team.home_fit is not None,
            team.home_fit or 0,
            team.vacancies,
        ),
        reverse=True,
    )

    return {
        "has_interests": True,
        "events": recommended_events,
        "teams": recommended_teams[:3],
    }


def live_matches():
    now = timezone.now()
    live = get_active_tournaments().filter(status="ongoing").order_by("-featured", "start_date")
    events = live.prefetch_related(
        Prefetch("contests", queryset=Contest.objects.select_related("left__team", "right__team")),
        Prefetch("registrations", queryset=TournamentRegistration.objects.filter(
            status="accepted").select_related("team").order_by("placement", "pk"), to_attr="entrants"),
    )
    for event in events:
        matches = list(event.contests.all())
        if matches:
            for match in matches:
                if match.dispute:
                    continue
                score = None
                if match.reviewer_id:
                    if match.left_score is None or match.right_score is None:
                        continue
                    score = f"{match.left_score} - {match.right_score}"
                yield event, match.left.team, match.right.team, match.label, score
        elif event.season_key:
            for label, start, left, right, winner in rounds(event, event.entrants, now):
                if left and right and not winner and start <= now:
                    yield event, left, right, label, None


def player_summary(user):
    events = get_active_tournaments().filter(
        registrations__status="accepted", registrations__lineup__player=user
    ).distinct()
    upcoming = events.filter(start_date__gt=timezone.now()).order_by("start_date").first()
    friendly = Friendly.objects.filter(
        Q(host__members=user) | Q(guest__members=user), status="accepted", starts__gt=timezone.now()
    ).select_related("host", "guest").first()
    if upcoming and friendly and upcoming.start_date <= friendly.starts:
        friendly = None
    return {
        "count": events.count(), "upcoming": upcoming, "friendly": friendly,
        "invites": user.team_requests.filter(kind="invite", status="pending").count(),
    }


def get_homepage_context(user, selection="", registration_enabled=True):
    events = get_active_tournaments().order_by("-featured", "start_date", "pk")
    live = events.filter(status="ongoing")
    upcoming = events.exclude(status="ongoing")
    now = timezone.now()
    available = upcoming.filter(
        status="open", registration_start__lte=now, registration_end__gt=now,
        filled_count__lt=F("max_teams"),
    )
    featured = list(live[:2])
    featured += list(upcoming[:3-len(featured)])
    if len(featured) < 3:
        featured += list(live.exclude(pk__in=[item.pk for item in featured])[:3-len(featured)])
    tabs = {"all": "All", "live": "Live", "upcoming": "Upcoming"}
    if registration_enabled:
        tabs["open"] = "Open Registration"
    if selection not in tabs:
        selection = "all"
    cards = featured if selection == "all" else list({
        "live": live, "upcoming": upcoming, "open": available
    }[selection][:6])

    recommendations = get_recommendations(user)
    suggested = [team.pk for team in recommendations["teams"]] if recommendations else []
    teams = list(get_recruiting_teams(user, suggested))
    for team in teams:
        decorate(team, user)
        team.starter_spots = max(0, team.capacity - team.size)
        team.reserve_spots = team.vacancies - team.starter_spots

    banned = set(UserBan.objects.active().values_list("user_id", flat=True))
    for team in teams + (recommendations["teams"] if recommendations else []):
        team.preview = [
            member.user for member in team.roster.all()
            if member.user.is_active and member.user_id not in banned
            and getattr(getattr(member.user, "player_card", None), "public", False)
        ][:5]
    if recommendations:
        if not registration_enabled:
            recommendations["events"] = []
        recommendations["events"] = [event for event in recommendations["events"] if event not in cards]
        pending = set(user.team_requests.filter(status="pending").values_list("team_id", flat=True))
        eligible = user.pk not in banned
        for team in recommendations["teams"]:
            team.can_request = eligible and team.pk not in pending

    champions = list(get_public_tournaments().filter(
        status="completed", winner__isnull=False, game__is_active=True, is_suspended=False
    ).exclude(winner_id__in=TeamBan.objects.active().values("team_id")).select_related(
        "winner", "game"
    ).prefetch_related(Prefetch("prizes", queryset=TournamentPrize.objects.filter(place=1),
                                to_attr="first_prizes")).order_by("-end_date", "-pk")[:3])
    return {
        "featured_tournaments": list(get_hero_tournaments()),
        "matches": list(live_matches()),
        "platform_statistics": get_platform_statistics(),
        "featured_games": list(get_featured_games()),
        "upcoming_tournaments": cards, "filters": tabs, "selection": selection,
        "has_events": bool(featured),
        "recruiting_teams": teams,
        "recommendations": recommendations,
        "summary": player_summary(user) if recommendations else None,
        "leaderboard_sections": get_homepage_leaderboard(),
        "champions": champions,
    }
