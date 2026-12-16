"""Install portraits only for local demo players with legacy placeholders."""
from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.files import File
from django.core.files.storage import default_storage
from django.core.management import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Profile
from apps.teams.models import PlayerCard


def season_portrait(index):
    path = f"profiles/season/avatars/{index}.jpg"
    if not default_storage.exists(path):
        source = finders.find(f"teams/season/player-{index}.jpg")
        if not source:
            raise CommandError(f"Missing portrait {index}")
        with open(source, "rb") as image:
            path = default_storage.save(path, File(image))
    return path


class Command(BaseCommand):
    help = "Replace legacy season placeholders without touching uploaded photos."

    @transaction.atomic
    def handle(self, **options):
        if not settings.DEBUG:
            raise CommandError("Local development only.")
        count = 0
        for card in PlayerCard.objects.exclude(demo_index=None).select_related("user__profile"):
            index = card.demo_index
            old = f"profiles/season/avatars/{index}.svg"
            if getattr(getattr(card.user, "profile", None), "avatar", None) == old:
                count += Profile.objects.filter(user_id=card.user_id, avatar=old).update(
                    avatar=season_portrait(index))
        self.stdout.write(f"Updated {count} demo portraits")
