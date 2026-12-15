from functools import wraps

from django.core.exceptions import PermissionDenied


def get_dashboard_role(user):

    if not user.is_authenticated or not user.is_active:
        return "guest"

    if user.is_superuser:
        return "administrator"

    groups = set(
        user.groups.values_list("name", flat=True)
    )

    if "Administrator" in groups:
        return "administrator"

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

            if role not in allowed_roles:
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

    if get_dashboard_role(actor) != "administrator":
        raise PermissionDenied

    if not allow_self and actor.pk == target.pk:
        raise PermissionDenied(
            "You cannot perform this action on yourself."
        )

    protected_target = (
        target.is_superuser
        or target.is_staff
        or target.groups.filter(
            name="Administrator"
        ).exists()
    )

    if protected_target and not actor.is_superuser:
        raise PermissionDenied(
            "Only superusers can manage administrators."
        )