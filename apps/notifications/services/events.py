from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Q
from django.urls import reverse

from ..models import Notification
from .email import (
    notify_after_commit,
    send_application_approved,
    send_application_rejected,
    send_application_submitted,
    send_event_email,
    send_organizer_revoked,
)
from .in_app import (
    create_notification,
    get_preferences,
)


@transaction.atomic
def dispatch_notification(
    *,
    recipient,
    title,
    message,
    category=Notification.Category.SYSTEM,
    url="",
    in_app=True,
    email_sender=None,
    email_args=(),
    mandatory=False,
):
    notification = None

    if in_app:
        notification = create_notification(
            recipient=recipient,
            title=title,
            message=message,
            category=category,
            url=url,
            mandatory=mandatory,
        )

    if email_sender is not None:
        preferences = get_preferences(recipient)

        email_allowed = (
            mandatory
            or preferences is None
            or preferences.email_enabled
        )

        if email_allowed:
            notify_after_commit(
                email_sender,
                *email_args,
            )

    return notification


def organizer_application_submitted(application):
    return dispatch_notification(
        recipient=application.user,
        title="Organizer Application Submitted",
        message=(
            f"Your organizer application "
            f"#{application.pk} has been submitted "
            "and is awaiting review."
        ),
        category=Notification.Category.ORGANIZER,
        url=reverse("accounts:organizer_applications"),
        email_sender=send_application_submitted,
        email_args=(application,),
        mandatory=True,
    )


def organizer_application_approved(application):
    return dispatch_notification(
        recipient=application.user,
        title="Organizer Application Approved",
        message=(
            "Congratulations! Your organizer application "
            "has been approved. You can now create "
            "and manage tournaments."
        ),
        category=Notification.Category.ORGANIZER,
        url=reverse("accounts:organizer_overview"),
        email_sender=send_application_approved,
        email_args=(application,),
        mandatory=True,
    )


def organizer_application_rejected(application):
    return dispatch_notification(
        recipient=application.user,
        title="Organizer Application Update",
        message=(
            "Your organizer application was not approved. "
            "Open your application history to review "
            "the administrator's feedback."
        ),
        category=Notification.Category.ORGANIZER,
        url=reverse("accounts:organizer_applications"),
        email_sender=send_application_rejected,
        email_args=(application,),
        mandatory=True,
    )


def organizer_role_revoked(user):
    return dispatch_notification(
        recipient=user,
        title="Organizer Role Update",
        message=(
            "Your organizer role has been revoked. "
            "Your player account remains available."
        ),
        category=Notification.Category.ORGANIZER,
        url=reverse("accounts:organizer_applications"),
        email_sender=send_organizer_revoked,
        email_args=(user,),
        mandatory=True,
    )

def notify_gaming_event(
    *,
    recipient,
    title,
    message,
    category,
    url="",
    email=True,
):
    player_card = getattr(recipient, "player_card", None)

    if (
        not recipient.is_active
        or (
            player_card is not None
            and player_card.demo_index is not None
        )
    ):
        return None

    return dispatch_notification(
        recipient=recipient,
        title=title,
        message=message,
        category=category,
        url=url,
        email_sender=send_event_email if email else None,
        email_args=(recipient, title, message),
    )


def notify_team(
    recipient,
    team,
    title,
    message,
    *,
    email=True,
):
    return notify_gaming_event(
        recipient=recipient,
        title=title,
        message=message,
        category=Notification.Category.TEAM,
        url=team.get_absolute_url(),
        email=email,
    )


def notify_tournament(
    recipient,
    event,
    title,
    message,
    *,
    email=True,
):
    return notify_gaming_event(
        recipient=recipient,
        title=title,
        message=message,
        category=Notification.Category.TOURNAMENT,
        url=event.get_absolute_url(),
        email=email,
    )


def tournament_recipients(
    event,
    statuses=("accepted",),
):
    User = get_user_model()

    return User.objects.filter(
        Q(
            appearances__entry__tournament=event,
            appearances__entry__status__in=statuses,
        )
        | Q(
            led_teams__registrations__tournament=event,
            led_teams__registrations__status__in=statuses,
        ),
        is_active=True,
    ).distinct()


def notify_tournament_participants(
    event,
    title,
    message,
    *,
    statuses=("accepted",),
    email=True,
    exclude_user_id=None,
):
    recipients = tournament_recipients(
        event,
        statuses=statuses,
    )

    if exclude_user_id is not None:
        recipients = recipients.exclude(
            pk=exclude_user_id
        )

    for recipient in recipients.iterator():
        notify_tournament(
            recipient,
            event,
            title,
            message,
            email=email,
        )