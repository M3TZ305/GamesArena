from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand
from django.db import transaction

from apps.games.catalog import TITLES
from apps.games.models import Game


class Command(BaseCommand):
    help = "Add six catalog titles and the Organizers group without changing user accounts."

    @transaction.atomic
    def handle(self, *args, **options):
        for name, genre, platform, size, description in TITLES:
            Game.objects.get_or_create(name__iexact=name, defaults={
                "name": name, "category": genre, "platform": platform,
                "team_size": size, "description": description,
            })
        group, _ = Group.objects.get_or_create(name="Organizers")
        group.permissions.add(Permission.objects.get(content_type__app_label="tournaments",
                                                     codename="add_tournament"))
        self.stdout.write("Game catalog and Organizers group ready.")
