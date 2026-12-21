"""Workspace selection is navigation state. Access always comes from the current user."""
from django.urls import reverse

LABELS = {
    "administrator": ("Admin dashboard", "grid"),
    "moderator": ("Moderation center", "shield-check"),
    "organizer": ("Organizer workspace", "trophy"),
    "captain": ("Team management", "people"),
    "player": ("Player hub", "controller"),
}


def spaces(request):
    if hasattr(request, "_spaces"):
        return request._spaces
    user = request.user
    if not user.is_authenticated or not user.is_active:
        return ()
    groups = getattr(user, "_dashboard_groups", None)
    if groups is None:
        groups = set(user.groups.values_list("name", flat=True))
    available = []
    if user.is_superuser or "Administrator" in groups:
        available.append("administrator")
    if user.is_superuser or "Moderator" in groups:
        available.append("moderator")
    if ("Organizers" in groups or user.is_superuser) and user.has_perm("tournaments.add_tournament"):
        available.append("organizer")
    if user.led_teams.exists():
        available.append("captain")
    if not groups.intersection({"Moderator", "Organizers"}):
        available.append("player")
    request._spaces = tuple(available)
    return request._spaces


def preferred(request):
    allowed = spaces(request)
    if not allowed:
        from django.core.exceptions import PermissionDenied
        raise PermissionDenied
    last = request.session.get("arena_space")
    if last in allowed:
        return last
    return "player" if allowed[0] == "captain" and "player" in allowed else allowed[0]


def context(request):
    choices = spaces(request)
    if not choices:
        return {}
    name = request.resolver_match.url_name
    if name == "administrator" and "administrator" not in choices and "moderator" in choices:
        name = "moderator"
    if name in choices:
        active = name
    elif name in {"ticket", "tickets"}:
        active = preferred(request)
    elif name == "report" and "player" in choices:
        active = "player"
    elif name in {"management_list", "management_action", "record"} and moderation_mode(request):
        active = "moderator"
    elif "administrator" in choices:
        active = "administrator"
    else:
        active = choices[0]
    if request.method == "GET" and name in choices and request.session.get("arena_space") != active:
        request.session["arena_space"] = active
    return {
        "space": active,
        "space_label": LABELS[active][0],
        "spaces": [(key, *LABELS[key], reverse("dashboard:" + key)) for key in choices],
    }


def moderation_mode(request):
    allowed = spaces(request)
    return "moderator" in allowed and (
        "administrator" not in allowed or preferred(request) == "moderator"
    )


MODERATION_ACTIONS = {
    "users": {"warn", "ban"}, "teams": {"warn", "ban"},
    "reports": {"close", "dismiss", "escalate"}, "matches": {"resolve"},
    "user-bans": set(), "team-bans": set(), "warnings": set(),
}


def limit_management(request, section, action=None):
    from django.core.exceptions import PermissionDenied
    if not moderation_mode(request):
        return False
    if section not in MODERATION_ACTIONS or (action and action not in MODERATION_ACTIONS[section]):
        raise PermissionDenied
    if request.GET.get("export") == "csv":
        raise PermissionDenied
    return True
