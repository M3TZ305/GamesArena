from datetime import timedelta

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from apps.teams.models import PlayerCard
from apps.tournaments.models import Tournament
from .services.leaderboard import get_homepage_leaderboard, get_ranked_entries


class RankingTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        call_command("seed_community")
        cls.event = Tournament.objects.filter(status="completed").select_related("winner", "game").first()

    def test_results_and_snapshot(self):
        event = self.event
        player = event.registrations.get(team=event.winner).lineup.first().player
        rows = get_ranked_entries("players", game=event.game)
        row = next(row for row in rows if row["entry"].user_id == player.pk)
        self.assertEqual((row["wins"], row["points"], row["played"]), (1, 100, 1))
        self.assertEqual(get_ranked_entries("teams", event.game)[0]["entry"], event.winner)
        PlayerCard.objects.filter(user=player).update(public=False)
        self.assertFalse(any(r["entry"].user_id == player.pk for r in get_ranked_entries("players")))
        Tournament.objects.filter(pk=event.pk).update(status="ongoing")
        self.assertEqual(get_ranked_entries("teams", event.game), [])

    def test_window_and_search(self):
        event = self.event
        Tournament.objects.filter(pk=event.pk).update(end_date=timezone.now()-timedelta(days=9))
        self.assertEqual(get_ranked_entries("teams", event.game, "weekly"), [])
        rows = get_ranked_entries("teams", event.game, "monthly")
        self.assertEqual(len(rows), 4)
        team = rows[-1]["entry"]
        self.assertEqual(get_ranked_entries("teams", event.game, "monthly", team.name)[0]["rank"], 4)

    def test_home_matches_full_leaderboard(self):
        response = self.client.get(reverse("main:home"))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, "Recent Champions")
        for section in response.context["leaderboard_sections"]:
            full = self.client.get(reverse("matches:leaderboard"), {"category": section["category"]})
            self.assertEqual(section["rows"], full.context["rows"][:5])
            self.assertContains(full, "standing-1")

    def test_personal_summary_and_empty_state(self):
        self.client.force_login(self.event.winner.captain)
        self.assertContains(self.client.get(reverse("main:home")), "My Matches")
        Tournament.objects.update(status="closed")
        self.assertEqual(get_homepage_leaderboard(), [])
        self.assertNotContains(self.client.get(reverse("main:home")), "leaderboard-preview-row")
