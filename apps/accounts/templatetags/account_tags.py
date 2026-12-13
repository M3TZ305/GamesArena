from django import template

register = template.Library()


@register.simple_tag
def account_role(user):
    if not user.is_authenticated or not user.is_active:
        return "guest"

    if (
        user.is_superuser
        or user.groups.filter(name="Administrator").exists()
    ):
        return "administrator"

    if user.groups.filter(name="Organizers").exists():
        return "organizer"

    if user.groups.filter(name="Player").exists():
        return "player"

    return "member"