from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction
from django.conf import settings
from django.contrib.auth import get_user_model
from apps.games.models import Game
from apps.teams.models import Team, PlayerCard
from apps.tournaments.models import Tournament


class Command(BaseCommand):
    help = "Load fictional competition records once on a new database."

    @transaction.atomic
    def handle(self, **options):
        users = get_user_model().objects
        if users.exists() or any(m.objects.exists() for m in (Game, Team, Tournament)):
            self.stdout.write("Existing site detected. No records changed.")
            return
        call_command("setup_groups")
        call_command("setup_dashboard")
        call_command("loaddata", str(settings.BASE_DIR / "deploy/season.json.gz"))
        counts = [model.objects.count() for model in (Game, Team, PlayerCard, Tournament)]
        if counts != [8, 32, 136, 112] or users.count() != 151 or any(
            u.has_usable_password() or u.is_staff or u.is_superuser
            or not u.email.endswith("@example.invalid") for u in users.all()
        ):
            raise CommandError("Unexpected demonstration data. Rolling back.")
        self.stdout.write(self.style.SUCCESS("Season imported and validated."))
