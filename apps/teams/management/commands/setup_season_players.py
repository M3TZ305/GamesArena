"""Opt-in local access for the reserved season roster only."""
from getpass import getpass

from django.conf import settings
from django.core.management import BaseCommand, CommandError, call_command
from django.db import connection, transaction
from django.utils import timezone

from apps.accounts.models import EmailVerification
from apps.teams.demo_names import identity
from apps.teams.models import PlayerCard


class Command(BaseCommand):
    help = "Prepare local season profiles and enable sign-in for previously disabled fictional players."

    def handle(self, **options):
        if not settings.DEBUG or connection.vendor != "sqlite":
            raise CommandError("Use only in a local DEBUG SQLite environment.")
        call_command("seed_community", stdout=self.stdout)
        call_command("refresh_demo_names", stdout=self.stdout)
        cards = PlayerCard.objects.filter(
            demo_index__range=(1, 136), user__is_active=True, user__is_staff=False,
            user__is_superuser=False, user__groups__name="Player", user__user_permissions__isnull=True,
        ).exclude(user__groups__permissions__isnull=False).select_related("user").prefetch_related("user__groups")
        players = []
        for card in cards:
            user = card.user
            expected = identity(card.demo_index - 1)[1].lower()
            if (user.username == expected and user.email == expected + "@example.invalid"
                    and len(user.groups.all()) == 1):
                players.append(user)
        if len(players) != 136:
            raise CommandError("Expected all 136 reserved Player accounts. No login changes made.")
        pending = [user for user in players if not user.has_usable_password()]
        if pending:
            password = getpass("Local season password (at least 8 characters): ")
            if len(password) < 8 or password != getpass("Confirm local season password: "):
                raise CommandError("Password too short or confirmation mismatch.")
            for user in pending:
                user.set_password(password)

        with transaction.atomic():
            call_command("seed_player_profiles", stdout=self.stdout)
            for user in pending:
                changed = type(user).objects.filter(
                    pk=user.pk, username=user.username, email=user.email, password__startswith="!",
                    is_active=True, is_staff=False, is_superuser=False,
                ).update(password=user.password)
                if changed != 1:
                    raise CommandError("Account changed during setup. Login changes rolled back.")
            now = timezone.now()
            for user in players:
                record, created = EmailVerification.objects.get_or_create(
                    user=user, defaults={"email": user.email, "verified_at": now})
                if not created and (record.email != user.email or not record.verified_at):
                    record.email = user.email
                    record.verified_at = now
                    record.code_hash = record.nonce = ""
                    record.expires_at = None
                    record.save(update_fields=["email", "verified_at", "code_hash", "nonce", "expires_at"])
        self.stdout.write(self.style.SUCCESS(
            f"Enabled {len(pending)} new logins. Verified {len(players)} local season emails."))
