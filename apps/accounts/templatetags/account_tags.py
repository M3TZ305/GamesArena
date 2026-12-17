from django import template

register = template.Library()


@register.simple_tag
def account_role(user):
    from apps.dashboard.permissions import get_dashboard_role
    return get_dashboard_role(user)
