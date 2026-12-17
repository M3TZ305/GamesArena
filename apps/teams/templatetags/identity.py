from django import template
from django.templatetags.static import static
from django.utils.html import format_html

register = template.Library()


# Dark artwork on transparent backgrounds needs a light tile in both themes.
DARK_CRESTS = {1, 3, 4, 7, 10, 13, 14, 20, 21, 22, 23, 25, 26, 27, 31}


@register.simple_tag
def crest(index):
    url = static(f"teams/season/team-{index}.png")
    tone = "crest-light" if index in DARK_CRESTS else "crest-dark"
    return format_html('<img class="{}" src="{}" alt="" loading="lazy">', tone, url)


@register.simple_tag(takes_context=True)
def player_name(context, person, alias=""):
    """Use account branding only for the owner or a published card."""
    viewer = context.get("user")
    if person == viewer or getattr(getattr(person, "player_card", None), "public", False):
        name = getattr(getattr(person, "profile", None), "gaming_name", "")
        if name:
            return name
    return alias or person.username
