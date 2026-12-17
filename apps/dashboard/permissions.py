from functools import wraps

from django.core.exceptions import PermissionDenied


def get_dashboard_role(user):

    if not user.is_authenticated or not user.is_active:
        return "guest"

    if user.is_superuser:
        return "administrator"

    if hasattr(user, "_dashboard_role"):
        return user._dashboard_role

    groups = getattr(user, "_dashboard_groups", None)
    if groups is None:
        groups = set(user.groups.values_list("name", flat=True))

    if "Administrator" in groups:
        return "administrator"

    if "Moderator" in groups:
        return "moderator"

    if "Organizers" in groups:
        return "organizer"

    if "Player" in groups:
        return "player"

    return "member"


def dashboard_role_required(*allowed_roles):

    def decorator(view_func):

        @wraps(view_func)
        def wrapped(request, *args, **kwargs):

            role = get_dashboard_role(request.user)
            request.user._dashboard_role = role

            # Cache only for this request, never across logins or permission changes.
            if role in {"administrator", "moderator"} and not request.user.is_superuser:
                if not hasattr(request.user, "_dashboard_overrides"):
                    request.user._dashboard_overrides = list(request.user.permission_overrides.values_list(
                        "permission__content_type__app_label", "permission__codename", "effect"
                    ))
            from .services.spaces import spaces
            allowed = spaces(request)
            if not any(key in allowed for key in allowed_roles):
                raise PermissionDenied(
                    "You do not have permission "
                    "to access this dashboard."
                )

            return view_func(request, *args, **kwargs)

        return wrapped

    return decorator


def require_user_management(
    actor,
    target,
    *,
    allow_self=False,
):

    if get_dashboard_role(actor) not in {"administrator", "moderator"}:
        raise PermissionDenied

    if not allow_self and actor.pk == target.pk:
        raise PermissionDenied(
            "You cannot perform this action on yourself."
        )

    protected_target = (
        target.is_superuser
        or target.is_staff
        or is_protected(target)
    )

    if protected_target and not actor.is_superuser:
        raise PermissionDenied(
            "Only superusers can manage administrators."
        )

def is_protected(user):
    if hasattr(user, "admin_group"):
        return user.admin_group
    return any(group.name in {"Administrator", "Moderator"} for group in user.groups.all())
