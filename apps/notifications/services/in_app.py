from django.core.exceptions import ValidationError
from django.utils import timezone
from django.utils.http import url_has_allowed_host_and_scheme

from ..models import Notification, NotificationPreference


def get_preferences(user):
    return NotificationPreference.objects.filter(
        user=user
    ).first()


def validate_notification_url(url):
    if not url:
        return ""

    if (
        not url.startswith("/")
        or url.startswith("//")
        or "\\" in url
        or any(ord(character) < 32 for character in url)
        or not url_has_allowed_host_and_scheme(
            url,
            allowed_hosts=set(),
        )
    ):
        raise ValidationError(
            "Notification URL must be an internal website path."
        )

    return url


def create_notification(
    *,
    recipient,
    title,
    message,
    category=Notification.Category.SYSTEM,
    url="",
    mandatory=False,
    **metadata,
):
    if not recipient.is_active:
        return None

    if not mandatory:
        preferences = get_preferences(recipient)

        if preferences and not preferences.in_app_enabled:
            return None

    notification = Notification(
        recipient=recipient,
        **metadata,
        title=title,
        message=message,
        category=category,
        url=validate_notification_url(url),
    )

    notification.full_clean()
    notification.save()

    return notification


def get_notifications(user):
    return Notification.objects.filter(
        recipient=user
    )


def get_unread_notifications(user):
    return get_notifications(user).filter(
        read_at__isnull=True
    )


def get_unread_count(user):
    return get_unread_notifications(user).count()


def mark_as_read(user, notification_id):
    return get_unread_notifications(user).filter(
        pk=notification_id
    ).update(
        read_at=timezone.now()
    )


def mark_all_as_read(user):
    return get_unread_notifications(user).update(
        read_at=timezone.now()
    )


def mark_as_unread(user, notification_id):
    return get_notifications(user).filter(
        pk=notification_id,
        read_at__isnull=False,
    ).update(
        read_at=None
    )


def delete_notification(user, notification_id):
    return get_notifications(user).filter(
        pk=notification_id
    ).delete()