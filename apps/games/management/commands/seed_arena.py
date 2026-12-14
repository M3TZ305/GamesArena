from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.games.catalog import MODES, ROLES, TITLES
from apps.games.models import Game


class Command(BaseCommand):
    help = "Add eight catalog titles and the Organizers group without changing user accounts."

    @transaction.atomic
    def handle(self, *args, **options):
        for name, genre, platform, size, description in TITLES:
            game, _ = Game.objects.get_or_create(name__iexact=name, defaults={
                "name": name, "category": genre, "platform": platform,
                "team_size": size, "description": description,
            })
            for count, label in MODES.get(game.slug, {size: f"{size}v{size}"}).items():
                game.modes.get_or_create(team_size=count, defaults={"name": label})
            for name in ROLES.get(game.slug, []):
                game.roles.get_or_create(name=name)
        group, _ = Group.objects.get_or_create(name="Organizers")
        group.permissions.add(Permission.objects.get(content_type__app_label="tournaments",
                                                     codename="add_tournament"))
        self.stdout.write("Game catalog and Organizers group ready.")
