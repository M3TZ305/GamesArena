import logging
from datetime import timedelta

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db import transaction
from django.template.loader import render_to_string
from django.utils import timezone

logger = logging.getLogger(__name__)


def send_email(subject, recipient, template, context, text_content):
    html_content = render_to_string(
        f"notifications/emails/{template}.html",
        context,
    )

    email = EmailMultiAlternatives(
        subject=subject,
        body=text_content,
        from_email=settings.DEFAULT_FROM_EMAIL,
        to=[recipient],
    )

    email.attach_alternative(html_content, "text/html")

    return email.send(fail_silently=False)


def send_verification_otp(user, code, expiry_minutes=None):
    name = user.first_name or user.username

    expiry_minutes = (
        expiry_minutes or settings.OTP_EXPIRY_SECONDS // 60
    )

    return send_email(
        subject="GameArena | Verify Your Email",
        recipient=user.email,
        template="verification_otp",
        context={
            "name": name,
            "code": code,
            "expiry_minutes": expiry_minutes,
        },
        text_content=(
            f"Hello {name},\n\n"
            f"Your GameArena verification code is {code}.\n"
            f"It expires in {expiry_minutes} minutes.\n"
            "Never share this code."
        ),
    )


def send_application_submitted(application):
    user = application.user
    name = user.first_name or user.username

    return send_email(
        subject="GameArena | Application Submitted",
        recipient=user.email,
        template="application_submitted",
        context={
            "name": name,
            "application": application,
        },
        text_content=(
            f"Hello {name},\n\n"
            f"Your application #{application.pk} has been submitted.\n"
            "You will be notified after review."
        ),
    )


def send_application_approved(application):
    user = application.user
    name = user.first_name or user.username

    return send_email(
        subject="GameArena | Application Approved",
        recipient=user.email,
        template="application_approved",
        context={
            "name": name,
            "application": application,
        },
        text_content=(
            f"Congratulations, {name}!\n\n"
            f"Your application #{application.pk} has been approved.\n"
            "You can now create and manage tournaments.\n\n"
            f"Administrator feedback: {application.admin_note or 'None'}"
        ),
    )


def send_application_rejected(application):
    user = application.user
    name = user.first_name or user.username

    cooldown_days = settings.ORGANIZER_APPLICATION_COOLDOWN_DAYS

    cooldown_end = application.reviewed_at + timedelta(
        days=cooldown_days
    )

    available_date = timezone.localtime(cooldown_end).strftime(
        "%d %B %Y, %I:%M %p %Z"
    )

    return send_email(
        subject="GameArena | Application Rejected",
        recipient=user.email,
        template="application_rejected",
        context={
            "name": name,
            "application": application,
            "cooldown_days": cooldown_days,
            "available_date": available_date,
        },
        text_content=(
            f"Hello {name},\n\n"
            f"Your application #{application.pk} was not approved.\n"
            f"Reason: {application.admin_note}\n\n"
            f"You can apply again on {available_date}."
        ),
    )


def send_organizer_revoked(user):
    name = user.first_name or user.username

    return send_email(
        subject="GameArena | Organizer Role Update",
        recipient=user.email,
        template="organizer_revoked",
        context={"name": name},
        text_content=(
            f"Hello {name},\n\n"
            "Your organizer role has been revoked.\n"
            "Your player account and application history are preserved."
        ),
    )


def notify_after_commit(sender, *args):
    def deliver():
        try:
            if sender(*args) != 1:
                logger.warning(
                    "Notification email was not submitted."
                )
        except Exception:
            logger.warning(
                "Notification email delivery failed."
            )

    transaction.on_commit(deliver)


def send_event_email(user, title, message):
    name = user.first_name or user.username

    return send_email(
        subject=f"GameArena | {title}",
        recipient=user.email,
        template="notification",
        context={
            "name": name,
            "title": title,
            "message": message,
        },
        text_content=(
            f"Hello {name},\n\n"
            f"{title}\n\n"
            f"{message}\n\n"
            "Sign in to GameArena for more details."
        ),
    )