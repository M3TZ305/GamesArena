from datetime import timedelta
from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.games.models import Game
from apps.tournaments.models import Tournament


@override_settings(DEBUG=False)
class ErrorPageTests(TestCase):
    def test_missing_page_and_ajax(self):
        self.assertContains(self.client.get("/missing/"), "Page unavailable", status_code=404)
        response = self.client.get("/missing/", HTTP_X_REQUESTED_WITH="XMLHttpRequest")
        self.assertEqual(response.status_code, 404)
        self.assertFalse(response.json()["success"])

    def test_denied_workspace(self):
        self.client.force_login(User.objects.create_user("visitor", email="visitor@example.org"))
        response = self.client.get(reverse("dashboard:moderator"))
        self.assertContains(response, "Access denied", status_code=403)

    def test_csrf_rejection(self):
        response = Client(enforce_csrf_checks=True).post(reverse("accounts:login"))
        self.assertContains(response, "Refresh required", status_code=403)

    def test_internal_failure_hides_details(self):
        with patch("apps.main.views.render", side_effect=RuntimeError("private diagnostic")):
            response = Client(raise_request_exception=False).get(reverse("main:about"))
        self.assertContains(response, "Something went wrong", status_code=500)
        self.assertNotContains(response, "private diagnostic", status_code=500)


class SubmissionTests(TestCase):
    def test_staff_can_search_tournament_admin(self):
        staff = User.objects.create_superuser("staff", email="staff@example.org")
        self.client.force_login(staff)
        url = reverse("admin:tournaments_tournament_changelist")
        self.assertContains(self.client.get(url, {"q": "Cup"}), "searchbar")

    @override_settings(PUBLIC_ASSET_CDN="https://cdn.example.org/files")
    def test_public_art_origin(self):
        from django.templatetags.static import static
        self.assertEqual(static("games/art/test.jpeg"), "https://cdn.example.org/files/games/art/test.jpeg")
        self.assertEqual(static("js/base.js"), "/static/js/base.js")


class HeroCarouselTests(TestCase):
    def test_one_public_tournament_per_game_without_changing_cards(self):
        host = User.objects.create_user("carousel-host")
        now = timezone.now()

        def cup(game, status, days, **kwargs):
            start = now + timedelta(days=days)
            return Tournament.objects.create(
                title=f"{game.name} {status} {days}", game=game, organizer=host, status=status,
                start_date=start, registration_start=start - timedelta(days=2),
                registration_end=start - timedelta(days=1), **kwargs,
            )

        games = [Game.objects.create(name=f"Game {i}", team_size=5, category="hero", platform="pc")
                 for i in range(9)]
        live = cup(games[0], "ongoing", -1)
        cup(games[0], "open", 1, featured=True)
        cup(games[1], "ongoing", -2, is_suspended=True)
        upcoming = [cup(game, "open", i + 2) for i, game in enumerate(games[1:7])]
        cup(games[7], "completed", -10)
        recent = cup(games[7], "completed", -5)
        cup(games[8], "draft", 3)
        response = self.client.get(reverse("main:home"))
        self.assertEqual(response.context["featured_tournaments"], [live, *upcoming, recent])
        self.assertEqual(len(response.context["upcoming_tournaments"]), 3)
        self.assertContains(response, 'data-bs-slide-to="7"')
        self.assertContains(response, "Completed tournament")

        directory = self.client.get(reverse("tournaments:list"))
        self.assertEqual(directory.context["slides"], response.context["featured_tournaments"])
        self.assertContains(directory, 'data-bs-slide-to="7"')
        self.assertContains(directory, 'id="homeHeroToggle"', count=1)
        self.assertContains(directory, live.get_absolute_url() + "#bracket")
        self.assertNotContains(directory, 'id="homeIntro"')
        # Pagination alone should keep the Discover header and both feeds.
        cup(games[0], "open", 1.5)
        for number in (2, 1):
            with self.subTest(page=number):
                result = self.client.get(reverse("tournaments:list"), {"page": number})
                self.assertEqual(result.context["page"].number, number)
                self.assertEqual(result.context["slides"], directory.context["slides"])
                self.assertContains(result, 'id="homeHeroCarousel"', count=1)
                self.assertContains(result, "Live now")
                self.assertContains(result, "Closing soon")
                self.assertContains(result, 'class="cup-search"')
        filtered = self.client.get(reverse("tournaments:list"), {"scope": "ongoing"})
        self.assertNotContains(filtered, 'id="homeHeroCarousel"')


class AboutTests(TestCase):
    def test_guest_and_member_actions(self):
        url = reverse("main:about")
        response = self.client.get(url)
        self.assertContains(response, "Get Started")
        self.assertContains(response, reverse("accounts:register"))
        self.assertContains(response, reverse("accounts:organizer_overview"))
        self.assertNotContains(response, "main-information-navigation")
        self.client.force_login(User.objects.create_user("member", email="member@example.org"))
        response = self.client.get(url)
        self.assertNotContains(response, "Get Started")
        self.assertContains(response, reverse("tournaments:list") + "?scope=open")

    def test_only_public_events_and_active_games_are_counted(self):
        user = User.objects.create_user("host", email="host@example.org")
        game = Game.objects.create(name="Test Arena", team_size=5, category="hero", platform="pc")
        now = timezone.now()
        for i, status in enumerate(["draft", "cancelled", "open", "completed", "ongoing"]):
            Tournament.objects.create(
                title=f"Cup {i}", game=game, organizer=user, status=status,
                is_suspended=status == "ongoing", registration_start=now,
                registration_end=now + timedelta(days=1), start_date=now + timedelta(days=2),
            )

        def counts():
            response = self.client.get(reverse("main:about"))
            return {name: count for name, count, _, _ in response.context["statistics"]}

        initial = counts()
        self.assertEqual(initial["Tournaments"], 2)
        game.is_active = False
        game.save(update_fields=["is_active"])
        updated = counts()
        self.assertEqual(updated["Games"], initial["Games"] - 1)
        self.assertEqual(updated["Tournaments"], 0)
