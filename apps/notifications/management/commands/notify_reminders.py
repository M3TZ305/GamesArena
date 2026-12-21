"""Run every minute, or run notify_reminders --watch in a dedicated process."""
from datetime import timedelta
from time import sleep

from django.core.management.base import BaseCommand
from django.db import close_old_connections, transaction
from django.db.models import Q
from django.utils import timezone

from apps.dashboard.services.announcements import process_due
from apps.notifications.models import ReminderDelivery
from apps.notifications.services.events import notify_tournament, notify_team, tournament_recipients
from apps.teams.models import Friendly
from apps.tournaments.models import Tournament


@transaction.atomic
def once(user, token, sender, *args, **options):
    _, created = ReminderDelivery.objects.get_or_create(recipient=user, token=token)
    if created:
        sender(user, *args, topic="reminder", **options)
    return int(created)


def deliver(now, *, email=True):
    count = 0
    events = Tournament.objects.filter(
        Q(start_date__lte=now + timedelta(days=1)) |
        Q(check_in_start__lte=now, check_in_end__gt=now),
        status__in=["open", "closed"], start_date__gt=now,
    )
    for event in events:
        if event.is_suspended:
            continue
        left = event.start_date - now
        if left <= timedelta(days=1):
            window = "1h" if left <= timedelta(hours=1) else "24h"
            token = f"start:{event.pk}:{event.start_date.timestamp()}:{window}"
            for user in tournament_recipients(event):
                count += once(user, token, notify_tournament, event, "Tournament starting soon",
                              f"{event} starts {timezone.localtime(event.start_date):%d %b at %H:%M} Riyadh time.",
                              anchor="#entry", priority="important", expires_at=event.start_date, email=email)
        if event.check_in_start and event.check_in_start <= now < event.check_in_end:
            urgent = event.check_in_end - now <= timedelta(minutes=10)
            rows = event.registrations.filter(status="accepted", checked_in_at=None).select_related("team__captain")
            for row in rows:
                token = f"attendance:{row.pk}:{event.check_in_end.timestamp()}:{urgent}"
                count += once(row.team.captain, token, notify_tournament, event,
                    "Check-in closes soon" if urgent else "Check-in is open",
                    f"{event} · Confirm {row.team} by {timezone.localtime(event.check_in_end):%H:%M} Riyadh time.",
                    anchor="#entry", priority="critical" if urgent else "important",
                    action_kind="checkin", reference=row.pk, expires_at=event.check_in_end, email=email)
    matches = Friendly.objects.filter(status="accepted", starts__gt=now,
        starts__lte=now + timedelta(minutes=30)).select_related("host__captain", "guest__captain")
    for match in matches:
        for team in (match.host, match.guest):
            for player in team.members.all():
                count += once(player, f"friendly:{match.pk}:{match.starts.timestamp()}", notify_team, team,
                    "Friendly starts soon", f"{match.host} vs {match.guest} · {timezone.localtime(match.starts):%H:%M} Riyadh time.",
                    tab="?tab=friendlies", expires_at=match.starts, email=email)
    return count


class Command(BaseCommand):
    help = "Send upcoming tournament, check-in and friendly reminders once per time window."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true")
        parser.add_argument("--in-app-only", action="store_true", help="Skip reminder emails.")

    def handle(self, **options):
        while True:
            close_old_connections()
            now = timezone.now()
            process_due(now, in_app_only=options["in_app_only"])
            count = deliver(now, email=not options["in_app_only"])
            self.stdout.write(f"Processed {count} reminder deliveries.")
            if not options["watch"]:
                break
            sleep(60)
