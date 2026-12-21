from urllib.parse import urlsplit

from django.conf import settings
from django.utils.functional import SimpleLazyObject

from .services.platform import get_platform_settings


def footer_socials():
    for link in settings.SOCIAL_LINKS:
        url = link["url"]
        if not url.startswith("https://"):
            continue
        try:
            parts = urlsplit(url)
        except ValueError:
            continue
        path = parts.path.strip("/")
        if parts.hostname:
            configured = path not in {"", "your-discord-link"}
            yield {**link, "url": url if configured else ""}


def platform_context(request):
    platform = get_platform_settings()

    navigation = {}
    if request.resolver_match and request.resolver_match.namespace == "dashboard":
        from .services.spaces import context
        from apps.main.services.support import ticket_nav_label
        navigation = context(request)
        navigation["ticket_label"] = ticket_nav_label(request.user)
    return {
        **navigation,
        "can_play": SimpleLazyObject(lambda: not request.user.is_authenticated or not request.user.competition_staff),
        "platform_settings": platform,
        "support_email": (
            platform.support_email or settings.SUPPORT_EMAIL
        ),
        "social_links": list(footer_socials()),
    }
