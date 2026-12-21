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
        cls.champion = cls.event.registrations.get(team=cls.event.winner)
        cls.runner, cls.third, cls.fourth = cls.event.registrations.exclude(pk=cls.champion.pk)
        for place, entry in enumerate([cls.champion, cls.runner, cls.third, cls.fourth], 1):
            entry.placement = place
            entry.save(update_fields=["placement"])

    def test_results_and_snapshot(self):
        event = self.event
        player = event.registrations.get(team=event.winner).lineup.first().player
        rows = get_ranked_entries("players", game=event.game)
        row = next(row for row in rows if row["entry"].user_id == player.pk)
        self.assertEqual((row["wins"], row["points"], row["played"]), (0, 105, 0))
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
            self.assertContains(full, 'id="ranking-guide"', count=1)
            self.assertContains(full, 'id="score-1"', count=1)
            self.assertContains(full, "No approved match scores")
            self.assertContains(full, "Win Rate")

    def test_personal_summary_and_empty_state(self):
        self.client.force_login(self.event.winner.captain)
        self.assertContains(self.client.get(reverse("main:home")), "My Matches")
        Tournament.objects.update(status="closed")
        self.assertEqual(get_homepage_leaderboard(), [])
        self.assertNotContains(self.client.get(reverse("main:home")), "leaderboard-preview-row")

    def test_approved_matches_and_placements(self):
        def fixture(stage, left, right, a, b, slot=0):
            return self.event.contests.create(stage=stage, slot=slot, left=left, right=right,
                left_score=a, right_score=b, reporter=left.team.captain, reviewer=self.event.organizer)

        fixture(4, self.third, self.champion, 1, 2)
        fixture(4, self.runner, self.fourth, 2, 0, 1)
        fixture(3, self.third, self.fourth, 2, 0)
        fixture(2, self.champion, self.runner, 2, 1)
        teams = get_ranked_entries("teams", self.event.game)
        self.assertEqual([r["points"] for r in teams], [125, 75, 45, 5])
        self.assertEqual([r["win_rate"] for r in teams], [100, 50, 50, 0])
        self.assertEqual([r["titles"] for r in teams], [1, 0, 0, 0])
        players = get_ranked_entries("players", self.event.game)
        for row in players:
            self.assertEqual(row["played"], 2)
            self.assertEqual(row["points"], sum(part[-1] for part in row["breakdown"]))
        self.assertEqual(players[0]["points"], 125)

    def test_live_approval_and_dispute(self):
        Tournament.objects.filter(pk=self.event.pk).update(status="ongoing", winner=None)
        game = self.event.contests.create(stage=4, slot=0, left=self.runner, right=self.third,
            left_score=1, right_score=2, reporter=self.runner.team.captain, dispute="Review")
        for category in ("teams", "players"):
            self.assertFalse(get_ranked_entries(category, self.event.game))
        game.reviewer = self.event.organizer
        game.save()
        rows = get_ranked_entries("teams", self.event.game)
        self.assertEqual([r["points"] for r in rows], [15, 5])
        self.assertEqual(rows[0]["entry"], self.third.team)
        game.left_score = 2
        game.save()
        self.assertFalse(get_ranked_entries("teams", self.event.game))

    def test_archived_knockout_records_require_complete_standings_and_no_fixtures(self):
        event = self.event
        Tournament.objects.filter(pk=event.pk).update(
            season_key="history:sample:1", rules="Single elimination with a third-place playoff.",
        )
        from django.apps import apps
        from apps.matches.season_archive import import_season
        self.assertEqual(import_season(apps), 4)
        self.assertEqual(import_season(apps), 0)
        teams = get_ranked_entries("teams", event.game)
        self.assertEqual([(r["wins"], r["losses"]) for r in teams], [(2, 0), (1, 1), (1, 1), (0, 2)])
        self.assertEqual([r["points"] for r in teams], [125, 75, 45, 5])
        players = get_ranked_entries("players", event.game)
        self.assertTrue(players)
        self.assertTrue(all(r["played"] == r["archived"] == 2 for r in players))
        self.assertEqual(players[0]["win_rate"], 100)
        event.registrations.filter(pk=self.fourth.pk).update(placement=None)
        self.assertFalse(any(r["played"] for r in get_ranked_entries("teams", event.game)))
        event.registrations.filter(pk=self.fourth.pk).update(placement=4)
        event.contests.create(stage=4, slot=0, left=self.champion, right=self.fourth, dispute="Pending")
        self.assertFalse(any(r["played"] for r in get_ranked_entries("teams", event.game)))
