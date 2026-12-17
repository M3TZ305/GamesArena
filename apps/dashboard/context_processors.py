from django.conf import settings

from .services.platform import get_platform_settings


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
        "social_links": [
            link
            for link in settings.SOCIAL_LINKS
            if link["url"].startswith("https://")
        ],
    }