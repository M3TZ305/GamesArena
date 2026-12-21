from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.contrib.staticfiles import finders
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .forms import RegisterForm
from .models import Profile, User


class AvatarTests(TestCase):
    data = dict(first_name="Test", last_name="Gamer", username="gamingexample",
                email="player@example.org", date_of_birth="2000-01-01",
                password1="Rock!9991blue", password2="Rock!9991blue", accept_terms="on")

    def test_all_icons_and_fallback(self):
        response = self.client.get(reverse("accounts:register"))
        self.assertContains(response, 'name="avatar_logo"', count=11)
        for key, _ in Profile.LOGOS:
            self.assertTrue(finders.find(f"accounts/avatars/{key}.png"))
        user = User.objects.create_user("other", email="other@example.org")
        self.assertTrue(user.profile.avatar_url.endswith("/avatars/default.png"))
        form = RegisterForm(self.data)
        self.assertTrue(form.is_valid(), form.errors)
        self.assertEqual(form.save().profile.avatar_logo, "default")

    @patch("apps.accounts.registration_views.send_verification_otp", return_value=1)
    def test_choice_survives_pending_verification(self, send):
        response = self.client.post(reverse("accounts:register"), dict(self.data, avatar_logo="wolf"))
        self.assertEqual(response.status_code, 302)
        user = User.objects.get(username=self.data["username"])
        self.assertFalse(user.is_active)
        self.assertTrue(user.profile.avatar_url.endswith("/wolf.png"))

    def test_reject_invalid_files_and_logos(self):
        form = RegisterForm(dict(self.data, avatar_logo="../oops"),
                            {"avatar": SimpleUploadedFile("bad.png", b"no")})
        self.assertIn("avatar_logo", form.errors)
        self.assertIn("avatar", form.errors)

    def test_upload_and_switch_to_logo(self):
        with TemporaryDirectory() as folder, self.settings(MEDIA_ROOT=folder):
            upload = SimpleUploadedFile("icon.png", Path(finders.find("accounts/avatars/wolf.png")).read_bytes(),
                                        "image/png")
            form = RegisterForm(dict(self.data, avatar_logo="rose"), {"avatar": upload})
            self.assertTrue(form.is_valid(), form.errors)
            user = form.save()
            user.refresh_from_db()
            self.assertTrue(user.profile.avatar)
            user.is_active = True
            user.save()
            self.client.force_login(user)
            for key in ("frost", "default"):
                response = self.client.post(reverse("accounts:edit_profile"),
                                            dict(first_name="Test", last_name="Gamer", avatar_logo=key),
                                            HTTP_X_REQUESTED_WITH="XMLHttpRequest")
                self.assertEqual(response.status_code, 200)
                user.refresh_from_db()
                self.assertFalse(user.profile.avatar)
                self.assertTrue(user.profile.avatar_url.endswith(f"/{key}.png"))


class ProfileSaveTests(TestCase):
    def test_profile_modal_outside_page_transition_layer(self):
        user = User.objects.create_user("modal-check", email="modal@example.org")
        self.client.force_login(user)
        response = self.client.get(reverse("accounts:profile"))
        self.assertContains(response, 'id="editProfileModal"', count=1)
        html = response.content.decode()
        self.assertLess(html.index("</main>"), html.index('id="editProfileModal"'))

    def test_edit_retry_and_change_avatar_without_losing_text(self):
        user = User.objects.create_user("profile-check", email="profile@example.org")
        self.client.force_login(user)
        url = reverse("accounts:edit_profile")
        headers = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
        data = dict(first_name="Ali", last_name="Salem", gaming_name="A", bio="Team captain")
        invalid = self.client.post(url, data, **headers)
        self.assertEqual(invalid.status_code, 400)
        self.assertIn("gaming_name", invalid.json()["errors"])

        data["gaming_name"] = "NewAlias"
        for logo in ("default", "frost"):
            data["avatar_logo"] = logo
            response = self.client.post(url, data, **headers)
            self.assertEqual(response.status_code, 200)
            self.assertTrue(response.json()["success"])
            user.refresh_from_db()
            self.assertEqual(user.profile.avatar_logo, logo)
            self.assertEqual(user.profile.bio, "Team captain")
            self.assertContains(self.client.get(reverse("accounts:profile")), "NewAlias")
