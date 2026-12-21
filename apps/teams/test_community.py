from pathlib import Path
from tempfile import TemporaryDirectory

from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse

from .models import PlayerCard, Team, TeamMembership, TournamentRoster


class CommunityTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.owner = get_user_model().objects.create_user("real", email="private@example.org")
        call_command("seed_community")
        cls.team = Team.objects.get(tag="VTX")
        cls.card = cls.team.captain.player_card

    def test_shared_identity_and_privacy(self):
        user = self.card.user
        game = self.team.game
        listing = user.game_profiles.get(game=game)
        listing.looking = True
        listing.alias = "PrivateGameAlias"
        listing.save()
        self.client.force_login(user)
        url = reverse("accounts:edit_profile")
        data = {"first_name": "FirstPrivate", "last_name": "LastPrivate", "gaming_name": "NewCaptain",
                "public_profile": "on", "discord_username": "private.contact"}
        with TemporaryDirectory() as directory, self.settings(MEDIA_ROOT=directory):
            image = SimpleUploadedFile("player.jpeg", Path(finders.find(game.art)).read_bytes(), "image/jpeg")
            response = self.client.post(url, dict(data, avatar=image), HTTP_X_REQUESTED_WITH="XMLHttpRequest")
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json()["success"])
            user.refresh_from_db()
            photo = user.profile.avatar.url
            self.assertContains(self.client.get(reverse("accounts:profile")), photo)
            overview = self.client.get(game.get_absolute_url())
            self.assertContains(overview, photo)
            self.assertNotContains(overview, reverse("games:profile", args=[game.slug]))
            self.assertNotContains(self.client.get(self.card.get_absolute_url()), "Edit game identity")
            self.client.force_login(self.owner)
            self.assertNotContains(self.client.get(reverse("accounts:profile")), "NewCaptain")
            paths = [self.card.get_absolute_url(), self.team.get_absolute_url()+"?tab=roster",
                     self.team.titles.get().get_absolute_url(), game.get_absolute_url()+"?tab=players",
                     reverse("teams:community")+"?q=NewCaptain"]
            for path in paths:
                response = self.client.get(path)
                self.assertContains(response, "NewCaptain")
                self.assertContains(response, photo)
                self.assertNotContains(response, "LastPrivate")
                self.assertNotContains(response, "private.contact")
                self.assertNotContains(response, "PrivateGameAlias")
            self.client.force_login(user)
            data.pop("public_profile")
            self.client.post(url, data)
            self.client.force_login(self.owner)
            self.assertEqual(self.client.get(paths[0]).status_code, 404)
            for path in paths[1:4]:
                response = self.client.get(path)
                self.assertNotContains(response, "NewCaptain")
                self.assertNotContains(response, photo)

    @override_settings(DEBUG=True)
    def test_individual_season_bios(self):
        from apps.teams.demo_bios import player_bio

        cards = PlayerCard.objects.filter(demo_index__isnull=False).select_related(
            "user__profile"
        ).prefetch_related("user__game_profiles__game", "user__game_profiles__roles")
        stories = set()
        for card in cards:
            listing, = card.user.game_profiles.all()
            role, = listing.roles.all()
            bio = card.user.profile.bio
            self.assertEqual(bio, player_bio(card.demo_index, listing.game, role))
            self.assertLessEqual(len(bio), 500)
            stories.add(bio.split(" | ")[1])
        self.assertEqual(len(stories), 136)
        profile = self.card.user.profile
        profile.bio = "My personal introduction"
        profile.save(update_fields=["bio"])
        call_command("seed_player_profiles", bios_only=True)
        profile.refresh_from_db()
        self.assertEqual(profile.bio, "My personal introduction")

    def test_profile_seed_is_repeatable(self):
        from apps.accounts.profile_views import get_profile_completion

        with TemporaryDirectory() as directory, self.settings(MEDIA_ROOT=directory, DEBUG=True):
            call_command("seed_player_profiles")
            call_command("seed_player_profiles")
            self.assertFalse(PlayerCard.objects.filter(user=self.owner).exists())
            for card in PlayerCard.objects.select_related("user__profile"):
                person = card.user
                self.assertFalse(person.has_usable_password())
                self.assertEqual(get_profile_completion(person, person.profile)["percentage"], 100)
                self.assertFalse(person.profile.avatar)
                self.assertNotEqual(person.profile.avatar_logo, "default")
                self.assertIn(person.profile.avatar_logo, dict(person.profile.LOGOS))
                self.assertFalse(person.profile.cover_image)
                self.assertTrue(finders.find(person.profile.season_art))
                self.assertIn("/games/art/", person.profile.cover_url)
            self.assertFalse(list(Path(directory).rglob("*")))

    def test_season_cover_can_be_replaced_and_removed(self):
        user = self.card.user
        self.client.force_login(user)
        url = reverse("accounts:edit_profile")
        data = {"first_name": "Test", "last_name": "Player", "gaming_name": "Captain"}
        with TemporaryDirectory() as directory, self.settings(MEDIA_ROOT=directory, DEBUG=True):
            call_command("seed_player_profiles")
            user.refresh_from_db()
            self.assertTrue(user.profile.season_art)
            cover = SimpleUploadedFile("cover.jpeg", Path(finders.find(self.team.game.art)).read_bytes(), "image/jpeg")
            self.client.post(url, {**data, "cover_image": cover})
            user.refresh_from_db()
            self.assertFalse(user.profile.season_art)
            self.assertTrue(user.profile.cover_image)
            self.assertEqual(user.profile.cover_url, user.profile.cover_image.url)
            self.client.post(url, {**data, "remove_cover": "on"})
            user.refresh_from_db()
            self.assertEqual(user.profile.cover_url, "")

    def test_local_player_access(self):
        from secrets import token_hex
        from unittest.mock import patch
        from django.core.management import CommandError
        from apps.accounts.models import EmailVerification

        secret = token_hex(10)
        target = "apps.teams.management.commands.setup_season_players.getpass"
        with self.settings(DEBUG=False), self.assertRaises(CommandError):
            call_command("setup_season_players")
        with TemporaryDirectory() as directory, self.settings(
            MEDIA_ROOT=directory, DEBUG=True, PASSWORD_HASHERS=["django.contrib.auth.hashers.MD5PasswordHasher"]
        ), patch(target, side_effect=[secret, secret]):
            call_command("setup_season_players")
            hashes = dict(get_user_model().objects.filter(player_card__demo_index__isnull=False)
                          .values_list("pk", "password"))
            self.assertEqual(len(set(hashes.values())), 136)
            call_command("setup_season_players")
            self.assertEqual(hashes, dict(get_user_model().objects.filter(pk__in=hashes).values_list("pk", "password")))
            self.assertEqual(EmailVerification.objects.filter(verified_at__isnull=False).count(), 136)
            self.assertFalse(EmailVerification.objects.filter(user=self.owner).exists())
            self.owner.refresh_from_db()
            self.assertFalse(self.owner.has_usable_password())
            self.assertTrue(self.client.login(username="g-rakan", password=secret))
            self.assertContains(self.client.get(reverse("accounts:profile")), ">Verified<")

    def test_safe_repeat(self):
        call_command("seed_community", mode="recruitment")
        self.assertEqual(Team.objects.count(), 32)
        self.assertEqual(TeamMembership.objects.count(), 120)
        self.assertEqual(PlayerCard.objects.count(), 136)
        self.assertEqual(TournamentRoster.objects.count(), 120)
        self.assertEqual(get_user_model().objects.count(), 137)
        self.assertFalse(self.team.captain.has_usable_password())
        self.assertFalse(PlayerCard.objects.filter(user=self.owner).exists())
        for team in Team.objects.select_related("game_mode"):
            self.assertEqual(team.capacity, team.members.count())

    def test_directory_and_career(self):
        self.assertContains(self.client.get(reverse("teams:community")), "136 players")
        self.assertContains(self.client.get(self.team.get_absolute_url()), self.card.get_absolute_url())
        for tab in ("overview", "games", "teams", "events", "badges", "activity"):
            response = self.client.get(self.card.get_absolute_url(), {"tab": tab})
            self.assertContains(response, self.card.user.profile.gaming_name)
            self.assertNotContains(response, "@example.invalid")
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(reverse("teams:compare"), {
            "player": [self.card.user.username, PlayerCard.objects.get(demo_index=2).user.username]}), "Omar")

    def test_opt_in(self):
        path = reverse("teams:player", args=[self.owner.username])
        self.assertEqual(self.client.get(path).status_code, 404)
        self.client.force_login(self.owner)
        self.client.post(reverse("teams:visibility"), {"publish": "yes"})
        response = self.client.get(path)
        self.assertContains(response, "@real")
        self.assertNotContains(response, self.owner.email)
        self.client.post(reverse("teams:visibility"))
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_results_stay_with_original_players(self):
        from .community import cards
        original = self.team.roster.exclude(user=self.team.captain).first()
        player = original.user
        original.delete()
        replacement = PlayerCard.objects.filter(user__teams=None).exclude(user=player).first()
        self.team.members.add(replacement.user)
        self.assertEqual(cards().get(user=player).wins, 1)
        self.assertEqual(cards().get(pk=replacement.pk).wins, 0)
        self.assertTrue(player.career.filter(action="left").exists())


    def test_names_and_legacy_links(self):
        self.assertFalse(PlayerCard.objects.filter(user__username__startswith="arena_").exists())
        user = self.card.user
        old = "arena_rakanx"
        user.username = old
        user.email = old + "@example.invalid"
        user.save()
        call_command("refresh_demo_names")
        call_command("refresh_demo_names")
        user.refresh_from_db()
        self.assertEqual(user.username, "g-rakan")
        self.assertRedirects(self.client.get(reverse("teams:player", args=[old])), self.card.get_absolute_url())
        self.assertEqual(user.appearances.count(), 1)

    def test_calendar_comparisons_and_recent(self):
        game = self.team.game
        self.client.force_login(self.card.user)
        self.assertContains(self.client.get(game.get_absolute_url()), "Your arena")
        self.assertContains(self.client.get(reverse("games:list")), "Recently viewed")
        for route in ("games:compare", "teams:compare_teams"):
            self.assertContains(self.client.get(reverse(route)), "duel-bars")
        event = self.team.titles.get()
        for view in ("month", "week"):
            response = self.client.get(reverse("tournaments:calendar"), {
                "team": self.team.slug, "view": view, "date": event.start_date.date().isoformat()})
            self.assertContains(response, event.title)
        self.assertContains(self.client.get(reverse("tournaments:list"), {"scope": "completed"}), self.team.name)

    def test_player_toolbar_by_viewer(self):
        url = self.card.get_absolute_url()
        guest = self.client.get(url)
        self.assertContains(guest, 'title="Share profile"')
        self.assertNotContains(guest, 'name="watch"')
        self.client.force_login(self.owner)
        page = self.client.get(url)
        self.assertContains(page, 'aria-label="Watch Player"')
        self.assertContains(page, 'aria-label="More player options"')
        self.assertContains(page, 'Report Player')
        self.assertContains(page, reverse("teams:compare") + "?player=" + self.card.user.username)
        watch = reverse("teams:watch", args=[self.card.user.username])
        self.client.post(watch, {"watch": "yes"})
        self.assertContains(self.client.get(url), 'aria-pressed="true"')
        self.client.post(watch, {"watch": "no"})
        self.assertContains(self.client.get(url), 'aria-pressed="false"')
        self.client.force_login(self.card.user)
        own = self.client.get(url)
        self.assertContains(own, "Preview public profile")
        self.assertNotContains(own, "Report Player")
        self.assertNotContains(self.client.get(url, {"preview": 1}), 'class="pc-toolbar"')

    def test_watch_privacy_and_passport(self):
        event = self.team.titles.get()
        url = reverse("tournaments:rate", args=[event.slug])
        self.client.force_login(self.owner)
        self.client.post(reverse("teams:watch", args=[self.card.user.username]), {"watch": "yes"})
        self.assertContains(self.client.get(reverse("teams:community"), {"watching": 1}), self.card.user.username)
        self.assertNotContains(self.client.get(event.get_absolute_url()), "Tournament passport")
        self.assertEqual(self.client.post(url, {"score": 5}).status_code, 404)
        self.client.force_login(self.card.user)
        self.assertContains(self.client.get(event.get_absolute_url()), "Tournament passport")
        for score in (3, 5, 9):
            self.client.post(url, {"score": score})
        self.assertEqual(event.ratings.get().score, 5)
        self.assertContains(self.client.get(event.get_absolute_url()), "5.0 / 5")

    def test_friendly_requires_both_captains(self):
        from datetime import timedelta
        from django.utils import timezone
        rival = Team.objects.get(tag="RVN")
        url = reverse("teams:friendly", args=[self.team.slug])
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.force_login(self.team.captain)
        starts = timezone.localtime() + timedelta(days=2)
        self.client.post(url, {"action": "send", "guest": rival.slug, "starts": starts.strftime("%Y-%m-%dT%H:%M")})
        row = self.team.outgoing_friendlies.get()
        self.client.post(url, {"action": "accept", "id": row.pk})
        row.refresh_from_db()
        self.assertEqual(row.status, "pending")
        self.client.force_login(rival.captain)
        self.assertContains(self.client.get(rival.get_absolute_url(), {"tab": "friendlies"}), "Accept")
        self.client.post(reverse("teams:friendly", args=[rival.slug]), {"action": "accept", "id": row.pk})
        query = {"team": rival.slug, "date": starts.date().isoformat()}
        self.assertContains(self.client.get(reverse("tournaments:calendar"), query), "vs Vortex Five")
        self.client.logout()
        self.assertNotContains(self.client.get(reverse("tournaments:calendar"), query), "vs Vortex Five")


class RecruitmentTests(TestCase):
    def test_vacancies_and_invites(self):
        call_command("seed_community", mode="recruitment")
        self.assertEqual(TeamMembership.objects.count(), 113)
        team = Team.objects.get(tag="STK")
        self.assertEqual(team.requests.count(), 2)
        self.client.force_login(team.captain)
        target = team.requests.get(kind="invite").user
        response = self.client.get(reverse("teams:compare"), {"player": target.username, "team": team.slug})
        self.assertContains(response, "Invite to Strike Force")
