"""Show demo players their latest simulated season result, without outbound mail."""
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.notifications.models import ReminderDelivery
from apps.notifications.services.events import notify_tournament
from apps.teams.models import TournamentRoster


class Command(BaseCommand):
    help = "Add a single season recap to each demo competitor's inbox."

    @transaction.atomic
    def handle(self, **options):
        seats = TournamentRoster.objects.filter(
            player__player_card__demo_index__isnull=False, player__is_active=True,
            entry__tournament__season_key__isnull=False, entry__tournament__status="completed",
            entry__status="accepted", entry__placement__isnull=False,
        ).select_related("player__player_card", "entry__team", "entry__tournament").order_by(
            "player_id", "-entry__tournament__start_date", "-pk")
        seen = set()
        added = 0
        for seat in seats.iterator():
            if seat.player_id in seen:
                continue
            seen.add(seat.player_id)
            event = seat.entry.tournament
            _, created = ReminderDelivery.objects.get_or_create(
                recipient=seat.player, token=f"demo-result:{event.pk}")
            if created:
                place = seat.entry.placement
                notice = notify_tournament(seat.player, event, "Season recap",
                    f"{seat.entry.team} placed #{place} in {event}. Local simulation.",
                    priority="achievement" if place <= 3 else "info", topic="achievement" if place <= 3 else "tournament",
                    email=False, anchor="#bracket")
                added += int(notice is not None)
        self.stdout.write(f"Added {added} demo recaps.")
