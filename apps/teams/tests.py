from django.contrib.auth import get_user_model
from django.test import TestCase

from apps.games.models import Game
from .models import Team


class TeamTests(TestCase):
    def setUp(self):
        self.captain, self.player, self.other = [
            get_user_model().objects.create_user(n, email=f"{n}@example.org") for n in ("cap", "user", "other")
        ]
        self.game = Game.objects.create(name="Game", team_size=2, category="sports", platform="pc")
        self.client.force_login(self.captain)
        self.client.post("/teams/create/", {"name": "Orbit", "tag": "orb", "game": self.game.pk, "is_recruiting": "on"})
        self.team = Team.objects.get()
        self.url = "/teams/orbit/action/"

    def test_invite_permissions_and_capacity(self):
        self.assertEqual(self.team.members.get(), self.captain)
        self.client.post(self.url, {"action": "invite", "username": "user"})
        self.client.post(self.url, {"action": "invite", "username": "user"})
        entry = self.team.requests.get()
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(self.url, {"action": "accept", "id": entry.pk}).status_code, 403)
        self.assertEqual(self.client.get("/teams/orbit/edit/").status_code, 404)
        self.client.force_login(self.player)
        self.assertContains(self.client.get("/teams/orbit/"), "Accept")
        self.client.post(self.url, {"action": "accept", "id": entry.pk})
        self.assertEqual(self.team.members.count(), 2)
        self.client.force_login(self.other)
        self.client.post(self.url, {"action": "join"})
        self.assertFalse(self.team.requests.filter(status="pending").exists())

    def test_join_and_transfer(self):
        self.client.force_login(self.player)
        self.client.post(self.url, {"action": "join"})
        self.client.force_login(self.captain)
        self.client.post(self.url, {"action": "accept", "id": self.team.requests.get().pk})
        self.client.post(self.url, {"action": "leave"})
        self.assertEqual(self.team.members.count(), 2)
        self.client.post(self.url, {"action": "transfer", "id": self.player.pk})
        self.team.refresh_from_db()
        self.assertEqual(self.team.captain, self.player)
        self.client.post(self.url, {"action": "leave"})
        self.assertEqual(self.team.members.get(), self.player)
        self.assertEqual(self.client.get(self.url).status_code, 405)
