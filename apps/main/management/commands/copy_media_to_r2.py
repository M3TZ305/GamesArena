from hashlib import sha256

from django.conf import settings
from django.core.files import File
from django.core.files.storage import FileSystemStorage, storages
from django.core.management.base import BaseCommand, CommandError

from apps.accounts.models import Profile
from apps.games.models import Game
from apps.main.models import Ticket
from apps.teams.models import Team
from apps.tournaments.models import Contest, Tournament


def checksum(storage, name):
    digest = sha256()

    with storage.open(name, "rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            digest.update(chunk)

    return digest.hexdigest()


class Command(BaseCommand):
    help = "Copy existing media to Cloudflare R2 and verify it."

    def add_arguments(self, parser):
        parser.add_argument("--copy", action="store_true")

    def handle(self, *args, **options):
        media = FileSystemStorage(location=settings.MEDIA_ROOT)
        support = FileSystemStorage(location=settings.BASE_DIR / "private_uploads")

        targets = [
            (Profile, "avatar", "r2_media"),
            (Profile, "cover_image", "r2_media"),
            (Game, "cover", "r2_media"),
            (Team, "logo", "r2_media"),
            (Tournament, "banner", "r2_media"),
            (Contest, "proof", "r2_private"),
            (Ticket, "attachment", "r2_private"),
        ]

        checked = set()
        failures = 0

        for model, field, alias in targets:
            remote = storages[alias]
            local = support if model is Ticket else media

            names = (
                model.objects
                .exclude(**{field: ""})
                .exclude(**{f"{field}__isnull": True})
                .order_by()
                .values_list(field, flat=True)
                .distinct()
            )

            for name in names:
                identity = (alias, name)

                if identity in checked:
                    continue

                checked.add(identity)

                try:
                    if model is Ticket and not name.startswith("support/"):
                        raise ValueError("Invalid attachment path.")
                    if not local.exists(name):
                        if remote.exists(name):
                            self.stdout.write(f"Cloud only: {alias}/{model._meta.label}.{field}")
                            continue
                        raise ValueError("File missing from both locations.")

                    if not remote.exists(name):
                        if not options["copy"]:
                            raise ValueError("Cloud file is missing.")

                        with local.open(name, "rb") as source:
                            saved_name = remote.save(name, File(source))

                        if saved_name != name:
                            raise ValueError("Cloud filename mismatch.")

                    if checksum(local, name) != checksum(remote, name):
                        raise ValueError("File checksum mismatch.")

                    self.stdout.write(
                        self.style.SUCCESS(f"Verified: {alias}/{name}")
                    )

                except Exception as error:
                    failures += 1
                    self.stderr.write(f"Failed: {model._meta.label}.{field} ({type(error).__name__})")

        if failures:
            raise CommandError(f"{failures} media files failed verification.")

        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully verified {len(checked)} media files."
            )
        )
