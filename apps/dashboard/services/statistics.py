from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.accounts.models import OrganizerApplication
from apps.games.models import Game
from apps.notifications.services.in_app import get_unread_count
from apps.teams.models import Team, TeamRequest
from apps.tournaments.models import (
    Tournament,
    TournamentRegistration,
)


def get_user_growth(days=7):
    User = get_user_model()

    today = timezone.localdate()
    first_day = today - timedelta(days=days - 1)

    registrations = (
        User.objects.filter(
            date_joined__date__gte=first_day,
            date_joined__date__lte=today,
        )
        .annotate(day=TruncDate("date_joined"))
        .values("day")
        .annotate(total=Count("pk"))
        .order_by("day")
    )

    counts = {
        row["day"]: row["total"]
        for row in registrations
    }

    peak = max(counts.values(), default=0) or 1

    result = []

    for offset in range(days):
        day = first_day + timedelta(days=offset)
        total = counts.get(day, 0)

        result.append({
            "label": day.strftime("%a"),
            "date": day,
            "total": total,
            "height": round(total / peak * 100),
        })

    return result


def get_administrator_statistics():
    User = get_user_model()

    users = User.objects.aggregate(
        total=Count("pk"),

        active=Count(
            "pk",
            filter=Q(is_active=True),
        ),

        inactive=Count(
            "pk",
            filter=Q(is_active=False),
        ),
    )

    return {
        "total_users": users["total"],
        "active_users": users["active"],
        "inactive_users": users["inactive"],

        "players": User.objects.filter(
            groups__name="Player",
            is_active=True,
        ).count(),

        "organizers": User.objects.filter(
            groups__name="Organizers",
            is_active=True,
        ).count(),

        "administrators": User.objects.filter(
            Q(is_superuser=True)
            | Q(groups__name="Administrator"),
            is_active=True,
        ).distinct().count(),

        "games": Game.objects.filter(
            is_active=True
        ).count(),

        "teams": Team.objects.count(),

        "tournaments": Tournament.objects.exclude(
            status=Tournament.Status.DRAFT,
        ).count(),

        "ongoing_tournaments": Tournament.objects.filter(
            status=Tournament.Status.ONGOING,
        ).count(),

        "pending_applications": (
            OrganizerApplication.objects.filter(
                status=OrganizerApplication.Status.PENDING,
            ).count()
        ),
    }


def get_player_statistics(user):
    entries = TournamentRegistration.objects.filter(
        Q(team__members=user)
        | Q(lineup__player=user),
        status=TournamentRegistration.Status.ACCEPTED,
    ).distinct()

    upcoming = entries.filter(
        tournament__start_date__gte=timezone.now(),
        tournament__status__in=[
            Tournament.Status.OPEN,
            Tournament.Status.CLOSED,
        ],
    )

    active = entries.filter(
        tournament__status=Tournament.Status.ONGOING,
    )

    invitations = TeamRequest.objects.filter(
        user=user,
        kind=TeamRequest.Kind.INVITE,
        status=TeamRequest.Status.PENDING,
    )

    join_requests = TeamRequest.objects.filter(
        team__captain=user,
        kind=TeamRequest.Kind.JOIN,
        status=TeamRequest.Status.PENDING,
    )

    return {
        "teams": user.teams.count(),

        "upcoming_tournaments": (
            upcoming.order_by()
            .values("tournament_id")
            .distinct()
            .count()
        ),

        "active_tournaments": (
            active.order_by()
            .values("tournament_id")
            .distinct()
            .count()
        ),

        "pending_invitations": invitations.count(),

        "pending_join_requests": join_requests.count(),

        "saved_games": user.saved_games.count(),

        "saved_teams": user.saved_teams.count(),

        "saved_tournaments": user.saved_events.count(),

        "unread_notifications": get_unread_count(user),
    }
