import json
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from django.core.files.storage import InMemoryStorage
from django.core.mail import EmailMultiAlternatives
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from apps.main.models import Ticket
from gamearena.brevo import BrevoBackend


class DeploymentTests(TestCase):
    def test_readiness(self):
        self.assertEqual(self.client.get("/healthz/").content, b"ok")

    def test_preview_drops_query_parameters(self):
        page = self.client.get("/?private=test", secure=True)
        self.assertContains(page, 'property="og:url" content="https://testserver/"')
        self.assertContains(page, 'property="og:image" content="https://testserver/static/')


@patch.dict("os.environ", {"BREVO_API_KEY": "mock-only"})
class MailTests(SimpleTestCase):
    def message(self, to="user@example.org"):
        mail = EmailMultiAlternatives("Title", "Plain", "Arena <a@example.org>", [to])
        mail.attach_alternative("<b>Hello</b>", "text/html")
        return mail

    @patch("gamearena.brevo.urlopen")
    def test_html(self, send):
        response = BytesIO(b'{"messageId":"test"}')
        response.status = 201
        send.return_value = response
        self.assertEqual(BrevoBackend().send_messages([self.message()]), 1)
        data = json.loads(send.call_args.args[0].data)
        self.assertEqual(data["htmlContent"], "<b>Hello</b>")
        self.assertEqual(data["textContent"], "Plain")

    @patch("gamearena.brevo.urlopen")
    def test_fictional_user(self, send):
        self.assertEqual(BrevoBackend().send_messages([self.message("a@example.invalid")]), 0)
        send.assert_not_called()

    @patch("gamearena.brevo.urlopen", side_effect=TimeoutError)
    def test_failure(self, send):
        self.assertEqual(BrevoBackend(fail_silently=True).send_messages([self.message()]), 0)
        with self.assertRaises(TimeoutError):
            BrevoBackend().send_messages([self.message()])


class CloudMigrationTests(TestCase):
    def test_support_uses_private_bucket_and_handles_remote_only(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "private_uploads" / "support" / "proof.png"
            source.parent.mkdir(parents=True)
            source.write_bytes(b"private support screenshot")
            Ticket.objects.create(subject="Test", message="Test", attachment="support/proof.png")
            public, private = InMemoryStorage(), InMemoryStorage()
            with self.settings(BASE_DIR=root, MEDIA_ROOT=root / "media"), patch(
                "apps.main.management.commands.copy_media_to_r2.storages",
                {"r2_media": public, "r2_private": private},
            ):
                call_command("copy_media_to_r2", copy=True)
                self.assertFalse(public.exists("support/proof.png"))
                self.assertEqual(private.open("support/proof.png").read(), source.read_bytes())
                source.unlink()
                call_command("copy_media_to_r2")
