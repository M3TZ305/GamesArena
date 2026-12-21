"""Populate an isolated development preview and serve it only on loopback."""
from datetime import timedelta
from secrets import token_urlsafe

from django.conf import settings
from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.management import BaseCommand, CommandError, call_command
from django.db import connection
from django.utils import timezone

from apps.games.models import Game
from apps.teams.models import Team
from apps.tournaments.rules import match_rules
from apps.tournaments.models import Tournament


def populate():
    call_command("seed_arena")
    password = token_urlsafe(14)
    users = get_user_model().objects
    host = users.create_user("ArenaStudio", email="host@example.test", password=password)
    host.groups.add(Group.objects.get(name="Organizers"))
    now = timezone.now()
    names = ["Nightfall Cup", "Boost League", "Summit Invitational", "Riyadh Derby", "Overtime Masters", "Final Round"]
    games = list(Game.objects.order_by("pk"))
    for i, title in enumerate(names):
        game = games[i]
        start = now + timedelta(days=[3, 5, 9, 2, -1, -5][i])
        event = Tournament.objects.create(
            game=game, organizer=host, title=title, featured=i == 0,
            description=f"A regional {game} competition. Build a roster and compete for the title.",
            rules="\n".join(match_rules(game.slug, game.team_size)) or "Confirm attendance before the draw.",
            prize_pool=(i + 1) * 2500, max_teams=4, platform=game.platform,
            mode="lan" if i == 3 else "online", venue="Riyadh" if i == 3 else "",
            region=["sa", "gcc", "mena", "sa", "global", "gcc"][i],
            registration_start=start - timedelta(days=7), registration_end=start - timedelta(hours=3),
            check_in_start=start - timedelta(hours=2), check_in_end=start - timedelta(minutes=30),
            start_date=start, end_date=start + timedelta(hours=4),
            status=["open", "open", "open", "open", "ongoing", "completed"][i],
        )
        for place, amount in enumerate([60, 30, 10], start=1):
            event.prizes.create(place=place, amount=event.prize_pool * amount // 100)
        event.announcements.create(body="Check-in opens two hours before the start. All times are in Riyadh.", pinned=True)
        for j in range([3, 2, 0, 4, 4, 4][i]):
            members = []
            for k in range(game.team_size):
                alias = f"player{i}{j}{k}"
                members.append(users.create_user(alias, email=f"{alias}@example.test"))
            team = Team.objects.create(name=f"{['Orbit', 'Storm', 'Apex', 'Nova'][j]} {i + 1}",
                                       tag=f"T{i}{j}", captain=members[0], game=game)
            team.members.add(*members)
            event.registrations.create(team=team, status="pending" if i == 1 and j == 1 else "accepted",
                                       checked_in_at=start - timedelta(hours=1) if i >= 4 else None)
            if i == 5 and j == 0:
                event.winner = team
                event.save(update_fields=["winner"])
    return host, password


class Command(BaseCommand):
    help = "Run a temporary tournament demo at 127.0.0.1:8011 with an isolated in-memory SQLite database."
    requires_system_checks = []

    def handle(self, *args, **kwargs):
        if not settings.DEBUG or connection.vendor != "sqlite" or connection.connection is not None:
            raise CommandError("Use a fresh development process with DEBUG and SQLite.")
        connection.settings_dict["NAME"] = "file:competition_preview?mode=memory&cache=shared"
        call_command("migrate", interactive=False, verbosity=0)
        host, password = populate()
        self.stdout.write(f"Temporary demo only: {host.username} / {password}")
        call_command("runserver", "127.0.0.1:8011", use_reloader=False, use_threading=False)
