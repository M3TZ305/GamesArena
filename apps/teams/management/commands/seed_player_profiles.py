"""Complete season profiles or refresh generated bios on reserved demo accounts."""
from datetime import date, timedelta
from random import Random

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.management import BaseCommand, CommandError
from django.db import transaction

from apps.accounts.models import Profile
from apps.teams.demo_bios import player_bio
from apps.teams.demo_names import identity
from apps.teams.models import PlayerCard



FAMILIES = {
    "Saudi Arabia": "Alharbi Alotaibi Alqahtani Alghamdi Aldosari Alshammari Alzahrani Almutairi Alshehri Alsubaie",
    "Kuwait": "Alajmi Alrashidi Almutairi Aldhafiri Alenezi",
    "Bahrain": "Alansari Alhaddad Almahroos Alzayani Alkoheji",
    "Oman": "Albalushi Alharthi Alhinai Alrawahi Albusaidi",
    "Qatar": "Alkuwari Almarri Alsulaiti Alkhulaifi Alkhater",
    "United Arab Emirates": "Almansoori Almazrouei Alnuaimi Alshamsi Alketbi",
}


def media(profile, index, game):
    if not profile.avatar and profile.avatar_logo == "default":
        profile.avatar_logo = Random(index).choice(Profile.LOGOS[1:])[0]

    if not profile.cover_image and not profile.season_art:
        if not game.art or not finders.find(game.art):
            raise CommandError(f"Missing game cover for {game}.")
        profile.season_art = game.art


class Command(BaseCommand):
    help = "Fill local season accounts without changing passwords, visibility, or real accounts."

    def add_arguments(self, parser):
        parser.add_argument("--bios-only", action="store_true",
                            help="Refresh only blank or legacy generated season bios, including demo logins.")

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
            if user.is_staff or user.is_superuser or (not options["bios_only"] and user.has_usable_password()):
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
            legacy = (
                profile.bio.startswith(f"{game} player from ") and " and practice on " in profile.bio
                or f"{game} / " in profile.bio and ". I work on " in profile.bio and " during " in profile.bio
            )
            if not profile.bio or legacy:
                roles = list(listing.roles.all())
                if len(games) != 1 or len(roles) != 1:
                    raise CommandError(f"Expected one game and role for season player {index}.")
                profile.bio = player_bio(index, game, roles[0])
                if options["bios_only"]:
                    Profile.objects.filter(pk=profile.pk).update(bio=profile.bio)
                    completed += 1
            if options["bios_only"]:
                continue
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
            media(profile, index, game)
            profile.save()
            completed += 1
        label = "Season bios updated" if options["bios_only"] else "Season profiles ready"
        self.stdout.write(f"{label}: {completed}.")
