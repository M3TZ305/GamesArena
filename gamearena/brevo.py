import json
import os
from email.utils import parseaddr
from urllib.request import Request, urlopen

from django.conf import settings
from django.core.mail.backends.base import BaseEmailBackend


def address(value):
    name, email = parseaddr(value)
    return {"email": email, **({"name": name} if name else {})}


class BrevoBackend(BaseEmailBackend):
    """Send the site's text and HTML mail without logging bodies or credentials."""

    def send_messages(self, email_messages):
        sent = 0
        for message in email_messages:
            if not message.recipients() or any(
                address(r)["email"].lower().endswith(".invalid") for r in message.recipients()
            ):
                continue
            try:
                message.message()  # Django header validation
                if message.attachments:
                    raise ValueError("Unsupported email attachment")
                payload = {"sender": address(message.from_email), "subject": message.subject}
                for key in ("to", "cc", "bcc"):
                    if recipients := getattr(message, key):
                        payload[key] = [address(r) for r in recipients]
                if message.reply_to:
                    payload["replyTo"] = address(message.reply_to[0])
                payload["htmlContent" if message.content_subtype == "html" else "textContent"] = message.body
                for content, mime in getattr(message, "alternatives", []):
                    if mime == "text/html":
                        payload["htmlContent"] = content
                request = Request(
                    "https://api.brevo.com/v3/smtp/email", data=json.dumps(payload).encode(),
                    headers={"api-key": os.environ["BREVO_API_KEY"], "Content-Type": "application/json"},
                )
                with urlopen(request, timeout=settings.EMAIL_TIMEOUT) as response:
                    if response.status != 201 or not json.load(response).get("messageId"):
                        raise OSError("Brevo did not confirm submission")
                sent += 1
            except Exception:
                if not self.fail_silently:
                    raise
        return sent
