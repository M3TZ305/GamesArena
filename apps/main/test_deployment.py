from io import BytesIO
import json
from unittest.mock import patch

from django.core.mail import EmailMultiAlternatives
from django.test import SimpleTestCase, TestCase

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
