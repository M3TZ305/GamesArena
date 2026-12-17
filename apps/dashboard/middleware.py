from django.shortcuts import render
from django.utils.deprecation import MiddlewareMixin

from .permissions import get_dashboard_role
from .services.platform import get_platform_settings


class PlatformMiddleware(MiddlewareMixin):

    def process_view(
        self,
        request,
        view_func,
        view_args,
        view_kwargs,
    ):

        platform = get_platform_settings()

        route = request.resolver_match.view_name

        if request.resolver_match.namespace == "dashboard" and request.user.is_authenticated:
            request.user._dashboard_groups = set(request.user.groups.values_list("name", flat=True))
        administrator = (
            get_dashboard_role(request.user)
            == "administrator"
        )

        if administrator:
            return None

        maintenance_exceptions = {
            "accounts:login",
            "accounts:logout",
            "accounts:password_reset",
            "accounts:password_reset_done",
            "accounts:password_reset_confirm",
            "accounts:password_reset_complete",
        }

        if (
            platform.maintenance_mode
            and route not in maintenance_exceptions
        ):

            response = render(
                request,
                "dashboard/maintenance.html",
                status=503,
            )

            response["Retry-After"] = "3600"
            response["Cache-Control"] = "no-store"

            return response

        feature_controls = {
            "accounts:register": (
                platform.registration_enabled,
                "New registrations are temporarily disabled.",
            ),
            "accounts:organizer_apply": (
                platform.organizer_applications_enabled,
                "Organizer applications are temporarily disabled.",
            ),
            "teams:create": (
                platform.team_creation_enabled,
                "Team creation is temporarily disabled.",
            ),
            "tournaments:create": (
                platform.tournament_creation_enabled,
                "Tournament creation is temporarily disabled.",
            ),
        }

        if route in feature_controls:

            enabled, message = feature_controls[route]

            if not enabled:

                return render(
                    request,
                    "dashboard/maintenance.html",
                    {"maintenance_message": message},
                    status=503,
                )

        return None