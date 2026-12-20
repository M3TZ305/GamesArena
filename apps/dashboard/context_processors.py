from urllib.parse import urlsplit

from django.conf import settings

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
        navigation = context(request)
    return {
        **navigation,
        "platform_settings": platform,
        "support_email": (
            platform.support_email or settings.SUPPORT_EMAIL
        ),
        "social_links": list(footer_socials()),
    }
