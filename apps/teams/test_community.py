from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import PlayerCard, Team, TeamMembership, TournamentRoster


class CommunityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user("real", email="private@example.org")
        call_command("seed_community")
        cls.team = Team.objects.get(tag="VTX")
        cls.card = cls.team.captain.player_card

    def test_safe_repeat(self):
        call_command("seed_community", mode="recruitment")
        self.assertEqual(Team.objects.count(), 32)
        self.assertEqual(TeamMembership.objects.count(), 120)
        self.assertEqual(PlayerCard.objects.count(), 136)
        self.assertEqual(TournamentRoster.objects.count(), 120)
        self.assertEqual(get_user_model().objects.count(), 137)
        self.assertFalse(self.team.captain.has_usable_password())
        self.assertFalse(PlayerCard.objects.filter(user=self.owner).exists())
        for team in Team.objects.select_related("game_mode"):
            self.assertEqual(team.capacity, team.members.count())

    def test_directory_and_career(self):
        self.assertContains(self.client.get(reverse("teams:community")), "136 players")
        self.assertContains(self.client.get(self.team.get_absolute_url()), self.card.get_absolute_url())
        for tab in ("overview", "games", "teams", "events", "badges", "activity"):
            response = self.client.get(self.card.get_absolute_url(), {"tab": tab})
            self.assertContains(response, "RakanX")
            self.assertNotContains(response, "@example.invalid")
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse("teams:compare"), {
            "player": ["arena_rakanx", "arena_noxx"]}), "NoxX")

    def test_opt_in(self):
        path = reverse("teams:player", args=[self.owner.username])
        self.assertEqual(self.client.get(path).status_code, 404)
        self.client.force_login(self.owner)
        self.client.post(reverse("teams:visibility"), {"publish": "yes"})
        response = self.client.get(path)
        self.assertContains(response, "@real")
        self.assertNotContains(response, self.owner.email)
        self.client.post(reverse("teams:visibility"))
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_results_stay_with_original_players(self):
        from .community import cards
        original = self.team.roster.exclude(user=self.team.captain).first()
        player = original.user
        original.delete()
        replacement = PlayerCard.objects.filter(user__teams=None).exclude(user=player).first()
        self.team.members.add(replacement.user)
        self.assertEqual(cards().get(user=player).wins, 1)
        self.assertEqual(cards().get(pk=replacement.pk).wins, 0)
        self.assertTrue(player.career.filter(action="left").exists())


class RecruitmentTests(TestCase):
    def test_vacancies_and_invites(self):
        call_command("seed_community", mode="recruitment")
        self.assertEqual(TeamMembership.objects.count(), 113)
        team = Team.objects.get(tag="STK")
        self.assertEqual(team.requests.count(), 2)
        self.client.force_login(team.captain)
        target = team.requests.get(kind="invite").user
        response = self.client.get(reverse("teams:compare"), {"player": target.username, "team": team.slug})
        self.assertContains(response, "Invite to STRIKE")
