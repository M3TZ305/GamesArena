from unittest.mock import patch

from django.test import Client, TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User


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
