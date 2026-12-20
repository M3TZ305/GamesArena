from datetime import timedelta

from django.contrib.auth import get_user_model
from django.db.models import Count, Exists, F, OuterRef, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from apps.accounts.models import EmailVerification
from apps.notifications.services.in_app import get_unread_count
from apps.teams.models import TeamRequest
from apps.tournaments.models import TournamentRegistration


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


def past_end_date():
    return Q(status__in=["open", "closed", "ongoing"], end_date__lt=timezone.now())


def verified_email():
    return Exists(EmailVerification.objects.filter(
        user_id=OuterRef("pk"), email=OuterRef("email"), verified_at__isnull=False,
    ))


def account_summary():
    users = get_user_model().objects.annotate(verified=verified_email())
    return users.aggregate(
        unverified=Count("pk", filter=Q(verified=False), distinct=True),
        total=Count("pk", distinct=True),
        enabled=Count("pk", filter=Q(is_active=True), distinct=True),
        inactive=Count("pk", filter=Q(is_active=False), distinct=True),
        players=Count("pk", filter=Q(groups__name="Player", is_active=True), distinct=True),
        moderators=Count("pk", filter=Q(groups__name="Moderator", is_active=True), distinct=True),
        organizers=Count("pk", filter=Q(groups__name="Organizers", is_active=True), distinct=True),
        administrators=Count("pk", filter=(
            Q(is_superuser=True) | Q(groups__name="Administrator")
        ) & Q(is_active=True), distinct=True),
    )


def confirmed_entries(user):
    return TournamentRegistration.objects.filter(
        lineup__player=user, tournament__is_suspended=False, status="accepted",
    ).distinct()


def get_player_statistics(user, now=None):
    now = now or timezone.now()
    finished = Q(tournament__status="completed")
    stats = confirmed_entries(user).aggregate(
        entries=Count("pk"),
        upcoming_tournaments=Count("tournament", distinct=True, filter=Q(
            tournament__start_date__gte=now, tournament__status__in=["open", "closed"])),
        awaiting_start=Count("tournament", distinct=True, filter=Q(
            tournament__start_date__lt=now, tournament__status__in=["open", "closed"])),
        active_tournaments=Count("tournament", distinct=True, filter=Q(tournament__status="ongoing")),
        finished=Count("pk", filter=finished),
        wins=Count("pk", filter=finished & Q(team_id=F("tournament__winner_id"))),
        podiums=Count("pk", filter=finished & Q(placement__range=(1, 3))),
    )
    stats.update(TeamRequest.objects.filter(
        Q(user=user, kind="invite") | Q(team__captain=user, kind="join"), status="pending",
    ).aggregate(
        pending_invitations=Count("pk", filter=Q(kind="invite")),
        pending_join_requests=Count("pk", filter=Q(kind="join")),
    ))
    stats["unread_notifications"] = get_unread_count(user)
    return stats
