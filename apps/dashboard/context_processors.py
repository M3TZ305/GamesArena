from django.conf import settings

from .services.platform import get_platform_settings


def platform_context(request):
    platform = get_platform_settings()

    return {
        "platform_settings": platform,
        "support_email": (
            platform.support_email or settings.SUPPORT_EMAIL
        ),
        "social_links": [
            link
            for link in settings.SOCIAL_LINKS
            if link["url"].startswith("https://")
        ],
    }