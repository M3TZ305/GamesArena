import re

from django.contrib.auth import get_user_model
from django.core.management import BaseCommand, CommandError
from django.db import transaction
from django.db.models import Q

from apps.teams.demo_names import CLUBS, identity
from apps.teams.models import PlayerCard, Team, TeamActivity


class Command(BaseCommand):
    help = "Rename only the original demo accounts and clubs, retaining IDs and team URLs."

    @transaction.atomic
    def handle(self, **options):
        users = get_user_model().objects
        changed = clubs = 0
        for card in PlayerCard.objects.select_related("user__profile").filter(demo_index__isnull=False):
            user = card.user
            old = user.username
            if not old.startswith("arena_") or user.has_usable_password() or user.email != old + "@example.invalid":
                continue
            first, alias = identity(card.demo_index - 1)
            username = alias.lower()
            email = username + "@example.invalid"
            if users.filter(Q(username__iexact=username) | Q(email__iexact=email)).exists():
                raise CommandError(f"Account collision: {username}. Rolled back.")
            card.previous_handle = old
            card.save(update_fields=["previous_handle"])
            user.username, user.first_name, user.email = username, first, email
            user.save(update_fields=["username", "first_name", "email"])
            user.profile.gaming_name = alias
            user.profile.save(update_fields=["gaming_name"])
            user.game_profiles.filter(alias__iexact=old[6:]).update(alias=alias)
            changed += 1
        for team in Team.objects.filter(demo_index__range=(1, len(CLUBS))):
            old = team.name
            if old.lower() != team.slug:
                continue
            name = CLUBS[team.demo_index - 1]
            if Team.objects.filter(name__iexact=name).exclude(pk=team.pk).exists():
                raise CommandError(f"Club collision: {name}. Rolled back.")
            team.name = name
            team.description = team.description.replace(old + " plays ", name + " plays ", 1)
            team.save(update_fields=["name", "description"])
            team.activity.filter(message=f"{old} founded.").update(message=f"{name} founded.")
            clubs += 1
        handles = dict(PlayerCard.objects.filter(demo_index__isnull=False, previous_handle__isnull=False)
                       .values_list("previous_handle", "user__username"))
        for log in TeamActivity.objects.filter(team__demo_index__isnull=False, private=True,
                message__startswith="Accepted into Demo Series ", message__contains="arena_"):
            updated = re.sub(r"\barena_\w+\b", lambda m: handles.get(m[0], m[0]), log.message)
            if updated != log.message:
                log.message = updated
                log.save(update_fields=["message"])
        self.stdout.write(f"Updated {changed} demo players and {clubs} clubs.")
