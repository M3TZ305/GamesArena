from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Permission
from django.test import TestCase
from django.utils import timezone

from apps.games.models import Game
from apps.teams.models import Team
from .models import Tournament
from .services import participants


class TournamentTests(TestCase):
    def setUp(self):
        self.host = self.player("host")
        self.host.user_permissions.add(Permission.objects.get(codename="add_tournament"))
        self.game = Game.objects.create(name="Game", team_size=1, category="sports", platform="pc")
        self.client.force_login(self.host)
        now = timezone.localtime()
        self.data = {"title": "Open Cup", "game": self.game.pk, "description": "Fixture", "rules": "Fair play",
                     "max_teams": 4, "prize_pool": 100,
                     "registration_start": (now - timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),
                     "registration_end": (now + timedelta(days=1)).strftime("%Y-%m-%dT%H:%M"),
                     "start_date": (now + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")}
        self.client.post("/tournaments/create/", self.data)
        self.event = Tournament.objects.get()
        self.url = self.event.get_absolute_url()

    def player(self, name):
        return get_user_model().objects.create_user(name, email=f"{name}@example.org")

    def act(self, user, action, **data):
        self.client.force_login(user)
        return self.client.post(self.url + "action/", {"action": action, **data})

    def team(self, name, player):
        team = Team.objects.create(name=name, tag=name, game=self.game, captain=player)
        team.members.add(player)
        return team

    def test_lifecycle(self):
        self.assertContains(self.client.get(self.url), "Publish")
        self.act(self.host, "open")
        for i in range(4):
            user = self.player(f"user{i}")
            team = self.team(f"T{i}", user)
            self.act(user, "register", team=team.pk)
            self.act(user, "register", team=team.pk)
            entry = self.event.registrations.get(team=team)
            self.assertContains(self.client.get(self.url), "Pending")
            self.act(self.host, "accept", entry=entry.pk)
        self.assertEqual(participants(self.event).count(), 4)
        self.act(self.host, "closed")
        self.act(self.host, "ongoing")
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, "ongoing")
        self.assertEqual(self.act(user, "withdraw", team=team.pk).status_code, 403)

    def test_private_draft_and_owner(self):
        actor = self.player("other")
        self.client.force_login(actor)
        self.assertEqual(self.client.get(self.url).status_code, 404)
        self.assertEqual(self.client.get("/tournaments/create/").status_code, 403)
        self.act(self.host, "open")
        self.assertEqual(self.act(actor, "cancelled").status_code, 403)
        self.assertEqual(self.client.post(self.url + "delete/").status_code, 404)
        self.act(self.host, "closed")
        self.act(self.host, "ongoing")
        self.event.refresh_from_db()
        self.assertEqual(self.event.status, "closed")

    def test_duplicate_player_and_withdrawal(self):
        self.act(self.host, "open")
        user = self.player("player")
        first = self.team("AA", user)
        second = self.team("BB", user)
        self.act(user, "register", team=first.pk)
        self.act(user, "register", team=second.pk)
        self.assertEqual(self.event.registrations.count(), 1)
        self.act(user, "withdraw", team=first.pk)
        self.act(user, "register", team=second.pk)
        self.assertEqual(self.event.registrations.get(status="pending").team, second)

    def test_invalid_form_keeps_input(self):
        response = self.client.post("/tournaments/create/", {**self.data, "prize_pool": -1})
        self.assertContains(response, "Open Cup")
        self.assertTrue(response.context["form"].errors)
        self.assertEqual(Tournament.objects.count(), 1)

    def test_registration_checks_and_locked_roster(self):
        self.act(self.host, "open")
        user = self.player("captain")
        team = self.team("AAA", user)
        self.game.team_size = 2
        self.game.save()
        self.act(user, "register", team=team.pk)
        self.assertFalse(self.event.registrations.exists())
        other = self.player("member")
        team.members.add(other)
        self.act(user, "register", team=team.pk)
        self.assertEqual(self.event.registrations.count(), 1)
        self.client.force_login(other)
        self.client.post(team.get_absolute_url() + "action/", {"action": "leave"})
        self.assertEqual(team.members.count(), 2)
        self.assertEqual(self.act(other, "withdraw", team=team.pk).status_code, 403)

    def test_expired_event_and_bad_id(self):
        self.act(self.host, "open")
        user = self.player("captain")
        team = self.team("AAA", user)
        self.event.registration_start = timezone.now() - timedelta(days=2)
        self.event.registration_end = timezone.now() - timedelta(hours=1)
        self.event.save(update_fields=["registration_start", "registration_end"])
        self.act(user, "register", team=team.pk)
        self.assertFalse(self.event.registrations.exists())
        self.assertEqual(self.act(user, "register", team="abc").status_code, 302)
        self.assertNotContains(self.client.get("/tournaments/?scope=open"), self.event.title)

    def test_public_filter_and_review(self):
        self.act(self.host, "open")
        user = self.player("captain")
        team = self.team("Test", user)
        self.assertContains(self.client.get("/tournaments/?scope=open"), self.event.title)
        self.act(user, "register", team=team.pk)
        self.client.force_login(self.host)
        self.assertContains(self.client.get(self.url), "Approve")
        entry = self.event.registrations.get()
        self.act(self.host, "reject", entry=entry.pk, reason="Review team name")
        self.client.force_login(user)
        self.assertContains(self.client.get(self.url), "Review team name")
        self.client.logout()
        self.assertNotContains(self.client.get(self.url), "Review team name")
