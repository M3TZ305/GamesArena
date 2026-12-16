from django import template
from django.templatetags.static import static
from django.utils.html import format_html

register = template.Library()


@register.simple_tag
def crest(index):
    url = static(f"teams/season/team-{index}.png")
    return format_html('<img src="{}" alt="" loading="lazy">', url)


@register.simple_tag
def portrait(index):
    url = static(f"teams/season/player-{index}.jpg")
    return format_html('<img src="{}" alt="" loading="lazy">', url)


@register.simple_tag(takes_context=True)
def player_name(context, person, alias=""):
    """Use account branding only for the owner or a published card."""
    viewer = context.get("user")
    if person == viewer or getattr(getattr(person, "player_card", None), "public", False):
        name = getattr(getattr(person, "profile", None), "gaming_name", "")
        if name:
            return name
    return alias or person.username
