from django.core.exceptions import PermissionDenied
from django.test import TestCase

from apps.accounts.models import User
from .models import UserBan
from .services import ban_user


class BanTests(TestCase):
    def test_player_cannot_ban_another_player(self):
        actor = User.objects.create_user("captain", email="captain@example.org")
        target = User.objects.create_user("guest", email="guest@example.org")
        with self.assertRaises(PermissionDenied):
            ban_user(actor, target, "Test", "permanent")
        self.assertFalse(UserBan.objects.exists())
