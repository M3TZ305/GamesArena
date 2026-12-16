from django.contrib.auth import get_user_model
from django.db.models import Case, Count, Q, When
from django.utils import timezone

from apps.games.hub import compatibility
from apps.games.models import Game
from apps.matches.services.leaderboard import get_homepage_leaderboard
from apps.moderation.models import TeamBan, UserBan
from apps.teams.discovery import teams as team_collection
from apps.teams.models import Team
from apps.tournaments.models import Tournament, TournamentRegistration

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


def get_featured_tournaments():
    return (
        get_public_tournaments()
        .filter(
            status__in=[
                Tournament.Status.OPEN,
                Tournament.Status.CLOSED,
            ],
            start_date__gte=timezone.now(),
            is_suspended=False,
            game__is_active=True,
        )
        .select_related("game", "game_mode")
        .order_by("-featured", "start_date", "pk")[:3]
    )


def get_platform_statistics():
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

    games = Game.objects.filter(is_active=True).count()
    tournaments = get_public_tournaments().count()

    return [
        {
            "label": "Players",
            "value": players,
            "icon": "bi-people",
        },
        {
            "label": "Teams",
            "value": teams,
            "icon": "bi-person-workspace",
        },
        {
            "label": "Games",
            "value": games,
            "icon": "bi-controller",
        },
        {
            "label": "Tournaments",
            "value": tournaments,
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
        .order_by("-active_tournament_count", "name")[:4]
    )


def get_active_tournaments():
    return (
        get_public_tournaments()
        .filter(
            is_suspended=False,
            game__is_active=True,
        )
        .filter(
            Q(status=Tournament.Status.ONGOING)
            | Q(
                status__in=[
                    Tournament.Status.OPEN,
                    Tournament.Status.CLOSED,
                ],
                start_date__gte=timezone.now(),
            )
        )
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


def get_upcoming_tournaments():
    return get_active_tournaments().order_by(
        Case(
            When(
                status=Tournament.Status.ONGOING,
                then=0,
            ),
            default=1,
        ),
        "start_date",
        "pk",
    )[:3]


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


def get_recruiting_teams(user):
    return get_recruiting_queryset(user).order_by(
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
            registration_end__gt=timezone.now(),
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


def get_homepage_context(user):
    return {
        "featured_tournaments": list(
            get_featured_tournaments()
        ),
        "platform_statistics": get_platform_statistics(),
        "featured_games": list(
            get_featured_games()
        ),
        "upcoming_tournaments": list(
            get_upcoming_tournaments()
        ),
        "recruiting_teams": list(
            get_recruiting_teams(user)
        ),
        "recommendations": get_recommendations(user),
        "leaderboard_sections": get_homepage_leaderboard(),
    }