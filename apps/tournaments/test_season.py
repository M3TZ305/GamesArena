from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

from django.core.management import call_command
from django.db.models import F, Sum
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.teams.community import cards
from .models import Tournament, TournamentRegistration


@override_settings(DEBUG=True)
class SeasonTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_community")
        call_command("seed_season")

    def test_season_and_awards(self):
        call_command("seed_season")
        self.assertEqual(Tournament.objects.count(), 112)
        self.assertEqual(Tournament.objects.filter(status="ongoing").count(), 4)
        self.assertEqual(Tournament.objects.filter(status="completed").count(), 88)
        self.assertFalse(Tournament.objects.annotate(total=Sum("prizes__amount")).exclude(total=F("prize_pool")).exists())
        self.assertFalse(TournamentRegistration.objects.filter(placement=1).exclude(team_id=F("tournament__winner_id")).exists())
        self.assertEqual(cards().filter(games_played__gt=0).count(), 136)
        self.assertEqual(self.client.get(reverse("tournaments:list")).context["page"][0].status, "ongoing")
        champion = cards().first()
        page = self.client.get(champion.get_absolute_url())
        self.assertContains(page, "Dynasty")
        self.assertGreater(page.context["record"]["total"], Decimal(0))
        self.assertContains(self.client.get(champion.user.teams.first().get_absolute_url(), {"tab":"trophies"}), "virtual prizes")
        event = Tournament.objects.filter(status="completed").first()
        self.assertContains(self.client.get(event.get_absolute_url()), "Final standings")
        self.assertContains(self.client.get(event.game.get_absolute_url(), {"tab": "tournaments"}), "SAR pool")

    def test_overdue_season_does_not_invent_results(self):
        live = Tournament.objects.filter(status="ongoing").first()
        self.assertContains(self.client.get(live.get_absolute_url()), "Semifinal 1")
        with patch("django.utils.timezone.now", return_value=live.end_date + timedelta(minutes=5)):
            call_command("seed_season")
        live.refresh_from_db()
        self.assertEqual(live.status, "ongoing")
        self.assertIsNone(live.winner_id)
        self.assertFalse(live.registrations.filter(placement__isnull=False).exists())
        self.assertFalse(live.contests.exists())
