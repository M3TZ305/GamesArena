import csv
import secrets
from datetime import date

from django.conf import settings
from django.contrib.auth.models import Group
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import EmailVerification, OrganizerApplication, Profile, User
from apps.accounts.season_staff import HOSTS, MODERATORS, assign_season_hosts
from apps.games.models import Game


class Command(BaseCommand):
    help = "Provision local season hosts and moderators without resetting existing credentials."

    def handle(self, **options):
        if not settings.DEBUG or connection.vendor != "sqlite":
            raise CommandError("Only available on a local DEBUG SQLite database.")
        with transaction.atomic():
            credentials = []
            games = {game.slug: game.art for game in Game.objects.all()}
            for role, rows in (("Organizers", HOSTS), ("Moderator", MODERATORS)):
                group = Group.objects.get(name=role)
                for index, (username, name, dob, slug, bio) in enumerate(rows):
                    email = username + "@example.invalid"
                    matches = User.objects.filter(Q(username__iexact=username) | Q(email__iexact=email))
                    if matches.exists():
                        if matches.count() != 1 or not matches.filter(
                            username=username, email=email, groups=group, is_staff=False, is_superuser=False
                        ).exists():
                            raise CommandError(f"Account conflict: {username}. No changes made.")
                        continue
                    if slug not in games:
                        raise CommandError("Run seed_arena before provisioning the local staff.")
                    first, last = name.split()
                    password = "Ga!" + secrets.token_urlsafe(18)
                    user = User.objects.create_user(
                        username=username, email=email, password=password, first_name=first, last_name=last,
                    )
                    user.groups.set([group])
                    permission = "tournaments.add_tournament" if role == "Organizers" else "dashboard.change_report"
                    if not user.has_perm(permission):
                        raise CommandError(f"Missing {permission} for {role}. Check the group configuration.")
                    Profile.objects.filter(user=user).update(
                        gaming_name=name, date_of_birth=date.fromisoformat(dob), country="Saudi Arabia",
                        bio=bio, discord_username=username,
                        avatar_logo=Profile.LOGOS[1 + index + (5 if role == "Moderator" else 0)][0],
                        season_art=games[slug],
                    )
                    EmailVerification.objects.create(user=user, email=email, verified_at=timezone.now())
                    if role == "Organizers":
                        OrganizerApplication.objects.create(
                            user=user, reason=bio, experience=f"Local season operations · {first}",
                            status=OrganizerApplication.Status.APPROVED, reviewed_at=timezone.now(),
                            admin_note="Fictional organizer provisioned for the local season.",
                        )
                    credentials.append([role, name, username, email, password])
            moved = assign_season_hosts()
            if credentials:
                directory = settings.BASE_DIR / "private_uploads"
                directory.mkdir(exist_ok=True)
                path = directory / ("staff-" + secrets.token_hex(5) + ".csv")
                with path.open("x", encoding="utf-8-sig", newline="") as out:
                    writer = csv.writer(out)
                    writer.writerow(["Role", "Name", "Username", "Email", "Password"])
                    writer.writerows(credentials)
                self.stdout.write(f"Local sign-in details: {path}")
        self.stdout.write(f"Created {len(credentials)} accounts. Assigned {moved} seasonal tournaments.")
