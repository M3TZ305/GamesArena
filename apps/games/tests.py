from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group, Permission
from django.contrib.staticfiles import finders
from django.core.management import call_command
from django.template.loader import render_to_string
from PIL import Image
from django.test import TestCase
from django.urls import reverse

from .catalog import GAME_ABOUT, SOURCES
from .forms import PlayerForm
from .models import Game, PlayerGameProfile


class CatalogTests(TestCase):
    def test_recent_shortcuts_and_clear(self):
        call_command("seed_arena")
        catalog = reverse("games:list")
        game = Game.objects.get(slug="rocket-league")
        self.client.get(game.get_absolute_url())
        response = self.client.get(catalog)
        self.assertContains(response, "Recently viewed")
        self.assertContains(response, 'value="clear_recent"')
        strip = response.content.decode().split('id="game-shortcuts"')[1].split("</section>")[0]
        self.assertIn(game.get_absolute_url(), strip)
        self.assertIn("rocket-league.webp", strip)
        self.assertIn("recent_games", self.client.cookies)
        response = self.client.post(catalog, {"action": "clear_recent"}, follow=True)
        self.assertNotContains(response, "Recently viewed")
        self.assertContains(response, reverse("games:compare"))
        self.assertTrue(Game.objects.filter(pk=game.pk).exists())

    def test_about_tab_describes_each_game_and_keeps_its_formats(self):
        call_command("seed_arena")
        self.assertSetEqual(set(Game.objects.values_list("slug", flat=True)), set(GAME_ABOUT))
        for game in Game.objects.all():
            with self.subTest(game=game.slug):
                response = self.client.get(game.get_absolute_url(), {"tab": "info"})
                for paragraph in GAME_ABOUT[game.slug]:
                    self.assertContains(response, paragraph, html=True)
                self.assertNotContains(response, "Trending means")
                self.assertContains(response, "Platforms")
                self.assertContains(response, "Roles")
                for mode in game.modes.all():
                    self.assertContains(response, mode.name)

    def test_catalog_and_filters(self):
        call_command("seed_arena")
        call_command("seed_arena")
        self.assertEqual(Game.objects.count(), 8)
        response = self.client.get(reverse("games:list"), {"category": "sports", "q": "Rocket"})
        self.assertContains(response, "rocket-league.webp")
        self.assertNotContains(response, "valorant.jpeg")
        self.assertEqual(self.client.get("/games/unknown/").status_code, 404)

    def test_game_permissions_and_archive(self):
        player = get_user_model().objects.create_user("player", email="player@example.org")
        self.client.force_login(player)
        self.assertEqual(self.client.get("/games/create/").status_code, 403)

        player.user_permissions.add(
            *Permission.objects.filter(
                content_type__app_label="games"
            )
        )

        self.assertEqual(
            self.client.get(
                reverse("dashboard:game_add")
            ).status_code,
            403,
        )

        admin = get_user_model().objects.create_superuser(
            "admin",
            email="admin@example.org",
            password="test-password",
        )
        self.client.force_login(admin)

        response = self.client.post(
            reverse("dashboard:game_add"),
            {
                "name": "Arena",
                "category": "sports",
                "description": "Test",
                "platform": "pc",
                "team_size": 3,
            },
        )

        self.assertEqual(response.status_code, 302)

        game = Game.objects.get(name="Arena")
        self.assertEqual(game.modes.get(team_size=3, is_active=True).name, "3v3")
        duplicate = self.client.post(reverse("dashboard:game_add"), {
            "name": "ARENA", "category": "sports", "description": "Test", "platform": "pc", "team_size": 3,
        })
        self.assertContains(duplicate, "This game name is already taken.")
        self.assertNotContains(duplicate, "unique_game_name")
        url = reverse(
            "dashboard:game_status",
            args=[game.pk],
        )

        self.client.post(url, {"action": "archive"})
        game.refresh_from_db()
        self.assertFalse(game.is_active)

        self.client.post(url, {"action": "restore"})
        game.refresh_from_db()
        self.assertTrue(game.is_active)

    def test_anonymous_access(self):
        for path in ["/teams/create/", "/tournaments/create/"]:
            self.assertRedirects(self.client.get(path), f"/accounts/login/?next={path}")

    def test_favorites_are_private_and_idempotent(self):
        game = Game.objects.create(name="Orbit", team_size=3, platform="pc", category="sports")
        user = get_user_model().objects.create_user("player", email="player@example.org")
        other = get_user_model().objects.create_user("other", email="other@example.org")
        self.client.force_login(user)
        url = game.get_absolute_url() + "save/"
        self.assertEqual(self.client.get(url).status_code, 405)
        for _ in range(2):
            self.client.post(url, {"action": "save"})
        self.assertEqual(user.saved_games.count(), 1)
        self.assertContains(self.client.get(game.get_absolute_url()), "Remove from favorites")
        self.assertContains(self.client.get("/games/?scope=saved"), "Orbit")
        self.client.force_login(other)
        self.assertNotContains(self.client.get("/games/?scope=saved"), "Orbit")
        self.client.force_login(user)
        self.client.post(url, {"action": "remove"})
        self.assertFalse(user.saved_games.exists())

class GameHubTests(TestCase):
    def setUp(self):
        call_command("seed_arena")
        self.game = Game.objects.get(slug="fortnite")
        self.other = Game.objects.get(slug="overwatch")
        self.duo = self.game.modes.get(team_size=2)
        self.captain = get_user_model().objects.create_user("cap", email="cap@example.org")
        self.player = get_user_model().objects.create_user("player", email="p@example.org")
        self.client.force_login(self.captain)
        self.team_data = {"game": self.game.pk, "name": "Comet", "tag": "CMT", "is_recruiting": "on"}
        self.profile_data = {"alias": "Blue", "platform": "PC", "language": "Arabic",
                             "region": "KSA", "availability": "Evenings", "skill": "Advanced",
                             "preferred_mode": self.duo.pk, "roles": [self.game.roles.first().pk]}

    def test_champions_link_to_tournament_and_winning_team(self):
        from datetime import timedelta
        from django.utils import timezone
        from apps.teams.models import Team
        from apps.tournaments.models import Tournament

        team = Team.objects.create(name="Comet", tag="CMT", game=self.game, captain=self.captain)
        now = timezone.now()
        event = Tournament.objects.create(
            title="Duo Cup", game=self.game, game_mode=self.duo, organizer=self.player,
            status="completed", winner=team, registration_start=now - timedelta(days=3),
            registration_end=now - timedelta(days=2), start_date=now - timedelta(days=1),
        )
        response = self.client.get(self.game.get_absolute_url(), {"tab": "champions"})
        self.assertContains(response, f'<a href="{event.get_absolute_url()}">{event}</a>', html=True)
        self.assertContains(
            response, f'<a href="{team.get_absolute_url()}"><i class="bi bi-trophy" aria-hidden="true"></i> {team}</a>',
            html=True,
        )

    def seed_profile(self, user, **values):
        form = PlayerForm({**self.profile_data, **values}, game=self.game,
                          instance=PlayerGameProfile(user=user, game=self.game))
        self.assertTrue(form.is_valid(), form.errors)
        return form.save()

    def test_game_profile_is_read_only_for_non_admins(self):
        url = reverse("games:profile", args=[self.game.slug])
        self.assertEqual(self.client.get(url).status_code, 403)
        self.assertEqual(self.client.post(url, self.profile_data).status_code, 403)
        self.assertFalse(self.game.players.exists())
        profile = self.seed_profile(self.player)
        self.player.user_permissions.add(*Permission.objects.filter(content_type__app_label="games"))
        for role in ("Player", "Moderator", "Organizers"):
            with self.subTest(role=role):
                self.player.groups.set([Group.objects.get_or_create(name=role)[0]])
                self.client.force_login(self.player)
                for tab in ("overview", "teams", "players"):
                    response = self.client.get(self.game.get_absolute_url(), {"tab": tab})
                    self.assertNotContains(response, url)
                    self.assertNotContains(response, reverse("games:edit", args=[self.game.slug]))
                self.assertEqual(self.client.get(url).status_code, 403)
                self.assertEqual(self.client.post(url, {**self.profile_data, "alias": "Changed"}).status_code, 403)
                self.assertEqual(self.client.post(url, {"action": "delete"}).status_code, 403)
                profile.refresh_from_db()
                self.assertEqual(profile.alias, "Blue")
        self.client.logout()
        self.assertEqual(self.client.get(url).status_code, 302)

    def test_administrator_can_manage_game_profile(self):
        self.player.groups.add(Group.objects.get_or_create(name="Administrator")[0])
        self.client.force_login(self.player)
        url = reverse("games:profile", args=[self.game.slug])
        self.assertContains(self.client.get(self.game.get_absolute_url()), url)
        self.assertEqual(self.client.get(url).status_code, 200)
        self.client.post(url, {**self.profile_data, "roles": [self.other.roles.first().pk]})
        self.assertFalse(self.game.players.exists())
        self.assertEqual(self.client.post(url, self.profile_data).status_code, 302)
        self.assertEqual(self.game.players.get().alias, "Blue")
        self.assertEqual(self.client.post(url, {**self.profile_data, "alias": "Green"}).status_code, 302)
        self.assertEqual(self.game.players.get().alias, "Green")
        self.assertEqual(self.client.post(url, {"action": "delete"}).status_code, 302)
        self.assertFalse(self.game.players.exists())

    def test_duo_default_and_bad_mode(self):
        self.assertEqual((self.duo.name, self.duo.team_size), ("Duo", 2))
        self.client.post("/teams/create/", {**self.team_data, "game_mode": self.other.modes.first().pk})
        self.assertFalse(self.game.teams.exists())
        self.client.post("/teams/create/", self.team_data)
        team = self.game.teams.get()
        self.assertEqual(team.game_mode, self.duo)
        team.members.add(self.player)
        self.assertNotContains(self.client.get("/teams/?scope=open"), team.name)
        self.assertContains(self.client.get(team.get_absolute_url()), "Duo")

    def test_mode_applies_to_teams_and_tournaments(self):
        from apps.tournaments.forms import TournamentForm
        from apps.tournaments.services import eligibility
        from django.utils import timezone
        from datetime import timedelta
        now = timezone.localtime()
        data = {"title": "Duo Cup", "game": self.game.pk, "max_teams": 4, "prize_pool": 0,
                "description": "Event", "rules": "Rules", "registration_start": now - timedelta(days=1),
                "registration_end": now + timedelta(days=1), "start_date": now + timedelta(days=2)}
        invalid = TournamentForm({**data, "game_mode": self.other.modes.first().pk})
        self.assertIn("game_mode", invalid.errors)
        form = TournamentForm(data)
        self.assertTrue(form.is_valid(), form.errors)
        event = form.save(commit=False)
        event.organizer = self.captain
        event.status = "open"
        event.save()
        self.client.post("/teams/create/", self.team_data)
        team = self.game.teams.get()
        self.assertFalse(dict(eligibility(event, team))["Complete roster"])
        team.members.add(self.player)
        self.assertTrue(all(ok for label, ok in eligibility(event, team)))
        squad = self.game.modes.get(team_size=4)
        large = TournamentForm({**data, "title": "Squad Cup", "game_mode": squad.pk})
        self.assertTrue(large.is_valid(), large.errors)
        cup = large.save(commit=False)
        cup.organizer = self.captain
        cup.status = "open"
        cup.save()
        self.assertFalse(dict(eligibility(cup, team))["Matching mode"])
        team.game_mode = squad
        team.save()
        self.assertFalse(dict(eligibility(cup, team))["Complete roster"])
        team.members.add(*(get_user_model().objects.create_user(f"mate{i}", email=f"mate{i}@example.org") for i in range(2)))
        self.assertTrue(all(ok for label, ok in eligibility(cup, team)))
        self.assertFalse(dict(eligibility(event, team))["Matching mode"])
        six = self.other.modes.get(team_size=6)
        self.client.post("/teams/create/", {**self.team_data, "game": self.other.pk,
                         "game_mode": six.pk, "name": "Six", "tag": "SIX"})
        self.assertEqual(self.other.teams.get().capacity, 6)

    def test_squad_team_and_profile(self):
        squad = self.game.modes.get(team_size=4)
        self.assertEqual(squad.name, "Squad")
        squad.full_clean()
        self.client.post("/teams/create/", {**self.team_data, "game_mode": squad.pk})
        team = self.game.teams.get()
        self.assertEqual(team.capacity, 4)
        self.seed_profile(self.captain, preferred_mode=squad.pk)
        self.assertContains(self.client.get("/games/?size=4"), "Squad")
        self.assertContains(self.client.get(team.get_absolute_url()), "Squad")

    def test_profile_privacy_invite_and_role_validation(self):
        self.client.post("/teams/create/", self.team_data)
        team = self.game.teams.get()
        listing = "/games/fortnite/?tab=players"
        profile = self.seed_profile(self.player)
        self.assertNotContains(self.client.get(listing), "Blue")
        invite = {"profile": profile.pk, "team": team.pk}
        self.assertEqual(self.client.post("/games/fortnite/invite/", invite).status_code, 404)
        profile.looking = True
        profile.save(update_fields=["looking"])
        self.client.logout()
        self.assertNotContains(self.client.get(listing), "Blue")
        self.client.force_login(self.captain)
        self.assertContains(self.client.get(listing), "Blue")
        self.client.post("/games/fortnite/invite/", invite)
        self.assertEqual(team.requests.get().user, self.player)

    def test_tabs_and_personalized_fit(self):
        self.client.post("/teams/create/", {**self.team_data, "wanted_roles": self.profile_data["roles"]})
        self.client.force_login(self.player)
        self.seed_profile(self.player)
        self.assertContains(self.client.get("/games/fortnite/?tab=teams"), "100% fit")
        self.assertContains(self.client.get("/games/?size=2"), "fortnite.jpeg")
        self.assertNotContains(self.client.get("/games/?size=6"), "fortnite.jpeg")
        for tab in ["overview", "teams", "tournaments", "players", "info", "leaders", "champions"]:
            self.assertEqual(self.client.get("/games/overwatch/", {"tab": tab}).status_code, 200)


class PosterTests(TestCase):
    def test_steam_posters_use_centered_capsules_at_all_widths(self):
        for slug in ("counter-strike-2", "overwatch"):
            with self.subTest(slug=slug):
                game = Game(slug=slug)
                html = render_to_string("arena/poster.html", {"game": game})
                self.assertIn(game.art, html)
                self.assertNotIn("counter-strike-2-wide", html)
                if slug == "overwatch":
                    self.assertIn('preserveAspectRatio="xMidYMid slice"', html)

    def test_official_art_dimensions(self):
        for slug in SOURCES:
            game = Game(slug=slug)
            with self.subTest(slug=slug), Image.open(finders.find(game.art)) as base:
                self.assertAlmostEqual(base.width / base.height, 16 / 9, delta=0.14)
                if game.responsive_art:
                    width, path, hd_width = game.responsive_art
                    self.assertEqual(base.width, width)
                    with Image.open(finders.find(path)) as hd:
                        self.assertEqual(hd.width, hd_width)
                        self.assertGreater(hd.width, base.width)
                        self.assertAlmostEqual(base.width / base.height, hd.width / hd.height, delta=0.01)

    def test_custom_poster_takes_priority(self):
        for slug in ("overwatch", "counter-strike-2", "valorant"):
            game = Game(slug=slug, cover="games/custom.png")
            html = render_to_string("arena/poster.html", {"game": game})
            self.assertIn("custom.png", html)
            self.assertNotIn("games/art/", html)
            html = render_to_string("arena/poster.html", {"game": game, "banner": {"url": "/event.png"}})
            self.assertIn("/event.png", html)
            self.assertNotIn("custom.png", html)
