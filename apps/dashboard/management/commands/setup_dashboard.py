from django.conf import settings
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

from apps.dashboard.models import PlatformSettings


class Command(BaseCommand):

    help = "Configure Administrator Dashboard permissions"

    def handle(self, *args, **options):

        administrator, _ = Group.objects.get_or_create(
            name="Administrator"
        )

        permissions = {

            "accounts": [
                "view_user",
                "add_user",
                "change_user",
                "view_organizerapplication",
                "change_organizerapplication",
                "review_organizer_application",
                "view_permissionoverride",
            ],

            "auth": [
                "view_group",
                "view_permission",
            ],

            "games": [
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

            "teams": [
                "view_team",
                "change_team",
                "view_teammembership",
                "change_teammembership",
            ],

            "tournaments": [
                "view_tournament",
                "change_tournament",
                "view_tournamentregistration",
                "change_tournamentregistration",
                "view_contest",
                "change_contest",
            ],

            "moderation": [
                "view_userban",
                "add_userban",
                "change_userban",
                "view_teamban",
                "add_teamban",
                "change_teamban",
                "view_warning",
                "add_warning",
            ],

            "notifications": [
                "view_notification",
                "add_notification",
            ],

            "dashboard": [
                "view_auditlog",
                "view_platformsettings",
                "change_platformsettings",
            ],
        }

        for app_label, codenames in permissions.items():

            queryset = Permission.objects.filter(
                content_type__app_label=app_label,
                codename__in=codenames,
            )

            administrator.permissions.add(*queryset)

            self.stdout.write(
                self.style.SUCCESS(
                    f"{app_label}: {queryset.count()} "
                    "permissions configured."
                )
            )

        PlatformSettings.objects.get_or_create(
            pk=1,
            defaults={
                "support_email": settings.SUPPORT_EMAIL,
            },
        )

        self.stdout.write(
            self.style.SUCCESS(
                "Administrator Dashboard configured."
            )
        )