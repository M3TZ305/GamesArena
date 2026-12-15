from django.conf import settings

from ..models import PlatformSettings


def get_platform_settings():
    return PlatformSettings.objects.filter(pk=1).first() or (
        PlatformSettings(
            pk=1,
            support_email=settings.SUPPORT_EMAIL,
        )
    )


def get_support_email():
    return (
        get_platform_settings().support_email
        or settings.SUPPORT_EMAIL
    )