from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse

from .models import Game


class CatalogTests(TestCase):
    def test_catalog_and_filters(self):
        call_command("seed_arena")
        call_command("seed_arena")
        self.assertEqual(Game.objects.count(), 6)
        response = self.client.get(reverse("games:list"), {"category": "sports", "q": "Rocket"})
        self.assertContains(response, "rocket-league.webp")
        self.assertNotContains(response, "valorant.jpeg")
        self.assertEqual(self.client.get("/games/unknown/").status_code, 404)

    def test_game_permissions_and_delete(self):
        player = get_user_model().objects.create_user("player", email="player@example.org")
        self.client.force_login(player)
        self.assertEqual(self.client.get("/games/create/").status_code, 403)
        player.user_permissions.add(*Permission.objects.filter(content_type__app_label="games"))
        self.client.post("/games/create/", {"name": "Arena", "category": "sports", "description": "Test",
                                           "platform": "pc", "team_size": 3, "is_active": "on"})
        self.assertEqual(self.client.get("/games/arena/").status_code, 200)
        self.client.get("/games/arena/delete/")
        self.assertTrue(Game.objects.exists())
        self.client.post("/games/arena/delete/")
        self.assertFalse(Game.objects.exists())

    def test_anonymous_access(self):
        for path in ["/teams/create/", "/tournaments/create/"]:
            self.assertRedirects(self.client.get(path), f"/accounts/login/?next={path}")
