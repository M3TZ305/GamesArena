from django.conf import settings
from django.db import transaction
from django.contrib.auth.models import Group, Permission
from django.core.management.base import BaseCommand

from apps.dashboard.models import PlatformSettings


class Command(BaseCommand):

    help = "Configure Administrator Dashboard permissions"

    @transaction.atomic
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
                "view_report", "change_report", "suspend_account", "end_sessions",
                "send_reset", "cancel_event",
                "resolve_dispute",

            ],
        }

        # Only replace the untouched migration defaults on an unused group.
        sensitive = {"disband_team", "permanent_ban", "export_records"}
        initial = {("dashboard", key) for key in sensitive | (set(permissions["dashboard"]) - {"view_auditlog"})}
        organizer = {("accounts", key) for key in permissions["accounts"] if "organizer" in key}
        current = set(administrator.permissions.values_list("content_type__app_label", "codename"))
        if current in (initial, initial | organizer) and not administrator.user_set.exists():
            legacy = administrator.permissions.filter(
                content_type__app_label="dashboard", codename__in=sensitive,
            )
            administrator.permissions.remove(*legacy)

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