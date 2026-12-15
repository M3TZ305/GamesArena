from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

from apps.accounts.models import OrganizerApplication


class Command(BaseCommand):

    help = "Create GameArena groups and permissions"

    def handle(self, *args, **options):

        player, _ = Group.objects.get_or_create(
            name="Player"
        )

        organizer, _ = Group.objects.get_or_create(
            name="Organizers"
        )

        administrator, _ = Group.objects.get_or_create(
            name="Administrator"
        )

        administrator_permissions = Permission.objects.filter(
            content_type__app_label="accounts",
            content_type__model=OrganizerApplication._meta.model_name,
            codename__in=[
                "view_organizerapplication",
                "change_organizerapplication",
                "review_organizer_application",
            ],
        )

        administrator.permissions.add(
            *administrator_permissions
        )

        game_permissions = Permission.objects.filter(
            content_type__app_label="games",
            content_type__model__in=[
                "game",
                "gamemode",
                "gamerole",
            ],
            codename__in=[
                "view_game",
                "add_game",
                "change_game",
                "view_gamemode",
                "add_gamemode",
                "change_gamemode",
                "view_gamerole",
                "add_gamerole",
                "change_gamerole",
            ],
        )

        administrator.permissions.add(*game_permissions)

        self.stdout.write(
            self.style.SUCCESS("Player group configured.")
        )

        self.stdout.write(
            self.style.SUCCESS("Organizer group configured.")
        )

        self.stdout.write(
            self.style.SUCCESS("Administrator group configured.")
        )

        self.stdout.write(
            self.style.SUCCESS(
                "GameArena groups configured successfully."
            )
        )