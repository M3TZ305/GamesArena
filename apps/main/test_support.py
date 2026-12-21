from pathlib import Path
from unittest.mock import patch

from django.contrib.auth.models import Group, Permission
from django.contrib.staticfiles import finders
from django.core import mail
from django.core.files.storage import InMemoryStorage
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse

from apps.accounts.models import User
from .models import Ticket, support_storage


@override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class SupportTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.player = User.objects.create_user("requester", email="player@example.org")
        cls.other = User.objects.create_user("another", email="another@example.org")
        cls.admin = User.objects.create_superuser("admin1", email="admin@example.org")
        cls.mod = User.objects.create_user("reviewer", email="reviewer@example.org")
        cls.mod.groups.add(Group.objects.get_or_create(name="Moderator")[0])
        cls.mod.user_permissions.add(*Permission.objects.filter(
            content_type__app_label="dashboard", codename__in=["view_report", "change_report"]
        ))
        cls.contact = reverse("main:contact")
        cls.data = {"subject": "Team access", "message": "Cannot open my team.", "category": "general"}

    def test_ticket_navigation_follows_access_and_ownership(self):
        tickets = reverse("dashboard:tickets")
        for user, label in ((self.admin, "Support Management"), (self.mod, "Support Tickets")):
            self.client.force_login(user)
            self.assertContains(self.client.get(tickets), f"<span>{label}</span>")
            self.assertContains(self.client.get(self.contact), label)

        self.other.groups.add(Group.objects.get_or_create(name="Organizers")[0])
        self.other.user_permissions.add(Permission.objects.get(
            content_type__app_label="tournaments", codename="add_tournament"))
        for user, space in ((self.player, "player"), (self.other, "organizer")):
            self.client.force_login(user)
            dashboard = reverse("dashboard:" + space)
            self.assertNotContains(self.client.get(dashboard), f'href="{tickets}"')
            self.assertNotContains(self.client.get(self.contact), f'href="{tickets}"')
            self.assertEqual(self.client.post(self.contact, self.data).status_code, 302)
            self.assertContains(self.client.get(dashboard), "<span>My Tickets</span>")
            self.assertContains(self.client.get(self.contact), "My Tickets")
            self.assertContains(self.client.get(tickets), "<h1>My Tickets</h1>")
            self.assertEqual(self.client.get(tickets).context["page_obj"].paginator.count, 1)

    def test_information_pages(self):
        self.assertRedirects(self.client.get(reverse("main:support")), self.contact)
        for name in ("terms", "privacy"):
            self.assertContains(self.client.get(reverse("main:" + name)), "<details", count=8)
        result = self.client.get(self.contact, {"category": "privacy"})
        self.assertFalse(result.context["form"].is_bound)
        self.assertEqual(result.context["form"]["category"].value(), "privacy")
        self.assertContains(result, "Sign in to report")
        self.assertRedirects(self.client.get(reverse("dashboard:tickets")),
                             reverse("accounts:login") + "?next=" + reverse("dashboard:tickets"),
                             fetch_redirect_response=False)

    def test_member_notifications_and_closed_ticket(self):
        self.client.force_login(self.player)
        response = self.client.post(self.contact, {**self.data, "guest_email": "fake@example.org"})
        ticket = Ticket.objects.get()
        url = reverse("dashboard:ticket", args=[ticket.pk])
        self.assertRedirects(response, url)
        self.assertEqual(ticket.guest_email, "")
        self.assertEqual(ticket.owner, self.player)
        self.assertTrue(self.mod.notifications.filter(url=url).exists())
        self.assertEqual(self.client.post(url, {"status": "closed", "message": "Done"}).status_code, 403)
        self.client.force_login(self.other)
        self.assertNotContains(self.client.get(reverse("dashboard:tickets")), ticket.reference)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.mod)
        self.assertContains(self.client.get(reverse("dashboard:tickets"), {"q": ticket.reference}), ticket.subject)
        for status in ("review", "resolved", "closed"):
            self.assertRedirects(self.client.post(url, {"status": status, "message": "Updated"}), url)
        self.assertEqual(self.client.post(url, {"status": "review"}).status_code, 403)
        self.assertEqual(ticket.updates.count(), 3)
        self.assertEqual(self.player.notifications.filter(url=url).count(), 4)
        self.client.force_login(self.player)
        self.assertContains(self.client.get(url), "Updated", count=3)

    def test_guest_appeal_and_failed_delivery(self):
        self.assertContains(self.client.post(self.contact, self.data), "This field is required")
        self.assertFalse(Ticket.objects.exists())
        response = self.client.post(self.contact, {
            **self.data, "guest_email": "guest@example.org", "category": "appeal",
        }, follow=True)
        ticket = Ticket.objects.get()
        self.assertContains(response, ticket.reference)
        url = reverse("dashboard:ticket", args=[ticket.pk])
        self.assertFalse(self.mod.notifications.filter(url=url).exists())
        self.client.force_login(self.mod)
        self.assertEqual(self.client.get(url).status_code, 404)
        self.client.force_login(self.admin)
        with patch("apps.main.services.support.send_mail", side_effect=OSError):
            with self.captureOnCommitCallbacks(execute=True):
                self.client.post(url, {"status": "review", "message": "Please confirm your reference."})
        update = ticket.updates.get()
        self.assertFalse(update.email_sent)
        with self.captureOnCommitCallbacks(execute=True):
            self.client.post(url, {"retry": update.pk})
        update.refresh_from_db()
        self.assertTrue(update.email_sent)
        self.assertEqual(mail.outbox[-1].to, ["guest@example.org"])
        self.assertIn(ticket.reference, mail.outbox[-1].subject)
        self.assertEqual(self.client.post(url, {"retry": update.pk}).status_code, 404)

    def test_attachment_access_and_validation(self):
        self.client.force_login(self.player)
        bad = SimpleUploadedFile("bad.png", b"not a screenshot")
        response = self.client.post(self.contact, {**self.data, "attachment": bad})
        self.assertIn("attachment", response.context["form"].errors)
        self.assertFalse(Ticket.objects.exists())
        field = Ticket._meta.get_field("attachment")
        with patch.object(field, "storage", InMemoryStorage()):
            image = Path(finders.find("games/art/overwatch.jpeg")).read_bytes()
            response = self.client.post(self.contact, {
                **self.data, "category": "privacy",
                "attachment": SimpleUploadedFile("shot.jpeg", image, "image/jpeg"),
            })
            self.assertEqual(response.status_code, 302)
            ticket = Ticket.objects.get()
            self.assertNotIn("shot.jpeg", ticket.attachment.name)
            url = reverse("dashboard:ticket_attachment", args=[ticket.pk])
            for user in (self.player, self.admin):
                self.client.force_login(user)
                response = self.client.get(url)
                self.assertEqual(b"".join(response.streaming_content), image)
                self.assertIn("no-store", response["Cache-Control"])
            for user in (self.mod, self.other):
                self.client.force_login(user)
                self.assertEqual(self.client.get(url).status_code, 404)

    def test_failed_upload_preserves_message_without_creating_ticket(self):
        self.client.force_login(self.player)
        image = Path(finders.find("games/art/overwatch.jpeg")).read_bytes()
        storage = Ticket._meta.get_field("attachment").storage
        with patch.object(storage, "save", side_effect=OSError):
            response = self.client.post(self.contact, {
                **self.data, "attachment": SimpleUploadedFile("shot.jpeg", image, "image/jpeg"),
            })
        self.assertContains(response, "Upload failed")
        self.assertContains(response, self.data["message"])
        self.assertFalse(Ticket.objects.exists())

    @override_settings(USE_R2_STORAGE=False)
    def test_storage_is_not_public(self):
        from django.conf import settings
        self.assertFalse(Path(support_storage().location).is_relative_to(settings.MEDIA_ROOT))

    def test_read_only_moderator_and_invalid_updates(self):
        ticket = Ticket.objects.create(owner=self.player, **self.data)
        url = reverse("dashboard:ticket", args=[ticket.pk])
        viewer = self.other
        group = Group.objects.get(name="Moderator")
        group.permissions.remove(Permission.objects.get(codename="change_report", content_type__app_label="dashboard"))
        viewer.groups.add(group)
        self.client.force_login(viewer)
        self.assertContains(self.client.get(url), ticket.reference)
        self.assertEqual(self.client.post(url, {"status": "review"}).status_code, 403)
        self.client.force_login(self.admin)
        for status in ("resolved", "invalid", "closed"):
            response = self.client.post(url, {"status": status})
            self.assertTrue(response.context["form"].errors)
        self.assertFalse(ticket.updates.exists())
        self.assertEqual(self.client.get(reverse("dashboard:ticket", args=[10**30])).status_code, 404)
