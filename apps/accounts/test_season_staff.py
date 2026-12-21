from datetime import timedelta
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth.models import Group
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.games.models import Game
from apps.teams.models import PlayerCard
from apps.tournaments.models import Tournament
from .models import User
from .profile_views import get_profile_context


@override_settings(DEBUG=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"])
class SeasonStaffTests(TestCase):
    def test_provision_and_reapply(self):
        call_command("seed_arena", stdout=StringIO())
        captain = User.objects.create_user("captain", email="captain@example.invalid")
        PlayerCard.objects.create(user=captain, demo_index=1)
        now = timezone.now()
        fields = dict(game=Game.objects.first(), organizer=captain, registration_start=now,
                      registration_end=now + timedelta(days=1), start_date=now + timedelta(days=2))
        event = Tournament.objects.create(title="Season", season_key="cup", **fields)
        custom = Tournament.objects.create(title="Custom", **fields)
        with TemporaryDirectory() as tmp, self.settings(BASE_DIR=Path(tmp)):
            call_command("seed_staff", stdout=StringIO())
            hashes = dict(User.objects.values_list("username", "password"))
            call_command("seed_staff", stdout=StringIO())
            self.assertEqual(hashes, dict(User.objects.values_list("username", "password")))
        event.refresh_from_db()
        custom.refresh_from_db()
        self.assertEqual(custom.organizer, captain)
        self.assertTrue(event.organizer.groups.filter(name="Organizers").exists())
        player = Group.objects.get(name="Player")
        for role, count, workspace, permission in (
            ("Moderator", 5, "moderator", "dashboard.change_report"),
            ("Organizers", 10, "organizer", "tournaments.add_tournament"),
        ):
            users = User.objects.filter(groups__name=role)
            self.assertEqual(users.count(), count)
            user = users.first()
            self.assertTrue(user.has_perm(permission))
            user.groups.add(player)
            player.user_set.add(user)
            self.assertFalse(user.groups.filter(name="Player").exists())
            self.assertEqual(get_profile_context(user)["completion"]["percentage"], 100)
            self.client.force_login(user)
            self.assertEqual(self.client.get(reverse("accounts:profile")).status_code, 200)
            self.assertEqual(self.client.get(reverse("dashboard:" + workspace)).status_code, 200)
            self.assertEqual(self.client.get(reverse("dashboard:player")).status_code, 403)
