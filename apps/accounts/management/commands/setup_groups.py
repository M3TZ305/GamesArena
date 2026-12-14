from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

from apps.accounts.models import OrganizerApplication


class Command(BaseCommand):

    help = "Create GameArena groups and permissions"

    def handle(self, *args, **options):

        # Create groups
        player, _ = Group.objects.get_or_create(
            name="Player"
        )

        organizer, _ = Group.objects.get_or_create(
            name="Organizers"
        )

        administrator, _ = Group.objects.get_or_create(
            name="Administrator"
        )

        # Administrator permissions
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