"""Complete only the reserved, non-login players from seed_community."""
from datetime import date, timedelta
from pathlib import Path
from random import Random

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.files import File
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import BaseCommand, CommandError
from django.db import transaction
from django.template.loader import render_to_string

from apps.accounts.models import Profile
from apps.teams.demo_names import identity
from apps.teams.models import PlayerCard
from apps.teams.templatetags.identity import portrait


FAMILIES = {
    "Saudi Arabia": "Alharbi Alotaibi Alqahtani Alghamdi Aldosari Alshammari Alzahrani Almutairi Alshehri Alsubaie",
    "Kuwait": "Alajmi Alrashidi Almutairi Aldhafiri Alenezi",
    "Bahrain": "Alansari Alhaddad Almahroos Alzayani Alkoheji",
    "Oman": "Albalushi Alharthi Alhinai Alrawahi Albusaidi",
    "Qatar": "Alkuwari Almarri Alsulaiti Alkhulaifi Alkhater",
    "United Arab Emirates": "Almansoori Almazrouei Alnuaimi Alshamsi Alketbi",
}
FOCUS = {
    "valorant": ["post-plant setups", "utility timing", "retake calls", "map control"],
    "fortnite": ["late rotations", "storm routes", "reboot timing", "landing routes"],
    "overwatch": ["objective control", "ultimate tracking", "team spacing", "payload fights"],
    "rocket-league": ["backboard reads", "kickoff routines", "boost paths", "aerial passes"],
    "league-of-legends": ["dragon setups", "wave management", "vision control", "lane swaps"],
    "counter-strike-2": ["economy calls", "smoke lineups", "map vetoes", "site retakes"],
    "ea-sports-fc": ["set pieces", "pressing triggers", "quick counters", "passing lanes"],
    "tekken-8": ["throw breaks", "frame traps", "sidesteps", "wall combos"],
}
HABITS = [
    "I review close rounds after practice.", "I keep a notebook of matchup tips.",
    "I like short calls and a steady pace.", "I study tournament replays on weekends.",
    "My warm-up starts with a practice set.", "I test a different strategy every week.",
    "I keep track of small mistakes between sets.", "I prefer long practice sessions with a clear goal.",
]


def media(profile, index, game):
    # Reuse the same trusted portrait template and original game cover as Teams.
    if not profile.avatar or not default_storage.exists(profile.avatar.name):
        path = f"profiles/season/avatars/{index}.svg"
        if not default_storage.exists(path):
            icon = render_to_string("teams/icon.html", portrait(index))
            path = default_storage.save(path, ContentFile(icon.encode()))
        profile.avatar = path
    if not profile.cover_image or not default_storage.exists(profile.cover_image.name):
        source = finders.find(game.art) if game.art else None
        if not source:
            raise CommandError(f"Missing game cover for {game}.")
        path = "profiles/season/covers/" + Path(source).name
        if not default_storage.exists(path):
            with open(source, "rb") as image:
                path = default_storage.save(path, File(image))
        profile.cover_image = path


class Command(BaseCommand):
    help = "Fill local season accounts without changing passwords, visibility, or real accounts."

    @transaction.atomic
    def handle(self, **options):
        if not settings.DEBUG:
            raise CommandError("Use this command in a development environment.")
        cards = PlayerCard.objects.filter(demo_index__isnull=False, user__email__endswith="@example.invalid"
            ).select_related("user__profile").prefetch_related(
                "user__game_profiles__game", "user__game_profiles__roles", "user__teammembership_set__team")
        completed = 0
        for card in cards:
            user = card.user
            if user.has_usable_password() or user.is_staff or user.is_superuser:
                continue
            index = card.demo_index
            rng = Random(625 + index)
            games = list(user.game_profiles.all())
            if not games:
                continue
            listing = games[0]
            game = listing.game
            first, handle = identity(index - 1)
            profile = getattr(user, "profile", None) or Profile(user=user)
            profile.country = profile.country or ("Saudi Arabia" if listing.region == "KSA" else "Kuwait")
            user.first_name = user.first_name or first
            user.last_name = user.last_name or rng.choice(FAMILIES.get(profile.country, FAMILIES["Saudi Arabia"]).split())
            user.save(update_fields=["first_name", "last_name"])
            profile.gaming_name = profile.gaming_name or listing.alias or handle
            profile.date_of_birth = profile.date_of_birth or date(1995, 1, 1) + timedelta(days=rng.randrange(4300))
            profile.discord_username = profile.discord_username or f"season.{user.username.replace('-', '_')}.{index:03d}"
            # Non-routable synthetic ID, displayed as a local label, never as a Steam link.
            profile.steam_profile = profile.steam_profile or f"https://steamcommunity.com/profiles/{index:017d}"
            seat = next((s for s in user.teammembership_set.all() if s.team.game_id == game.pk), None)
            if not listing.goal:
                listing.goal = seat.team.goal if seat else "competitive"
                listing.save(update_fields=["goal"])
            if not profile.bio or profile.bio.startswith(f"{game} player from ") and " and practice on " in profile.bio:
                role = next((r.name for r in listing.roles.all()), "Flex")
                focus = rng.choice(FOCUS.get(game.slug, ["team play"]))
                profile.bio = (f"{profile.gaming_name} · {game} / {role}. I work on {focus} during "
                               f"{listing.availability} on {listing.platform}. {rng.choice(HABITS)}")
            media(profile, index, game)
            profile.save()
            completed += 1
        self.stdout.write(f"Season profiles ready: {completed}.")
