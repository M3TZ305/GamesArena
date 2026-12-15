from .services.platform import get_platform_settings


def platform_context(request):

    platform = get_platform_settings()

    return {
        "platform_settings": platform,
        "support_email": (
            platform.support_email
            or __import__(
                "django.conf",
                fromlist=["settings"],
            ).settings.SUPPORT_EMAIL
        ),
    }
