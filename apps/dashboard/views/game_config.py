from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import (
    require_GET,
    require_http_methods,
    require_POST,
)

from apps.games.models import (
    GameMode,
    GameRole,
    PlayerGameProfile,
)
from apps.teams.models import TeamMembership

from ..forms import (
    DashboardGameModeForm,
    DashboardGameRoleForm,
)
from ..permissions import dashboard_role_required
from ..services.audit import record_audit
from ..services.management import (
    management_success,
    render_management_form,
)

CONFIG = {
    "modes": (
        GameMode,
        DashboardGameModeForm,
        "Game Modes",
    ),
    "roles": (
        GameRole,
        DashboardGameRoleForm,
        "Game Roles",
    ),
}


def get_config(kind):
    if kind not in CONFIG:
        raise Http404

    return CONFIG[kind]


def check_permission(user, model, action):
    permission = f"games.{action}_{model._meta.model_name}"

    if not user.has_perm(permission):
        raise PermissionDenied


@never_cache
@login_required
@dashboard_role_required("administrator")
@require_GET
def config_list(request, kind):

    model, _, title = get_config(kind)

    check_permission(request.user, model, "view")

    queryset = model.objects.select_related(
        "game"
    ).order_by("game__name", "name", "pk")

    search = request.GET.get("q", "").strip()[:100]
    status = request.GET.get("status", "")

    if search:
        queryset = queryset.filter(
            Q(name__icontains=search)
            | Q(game__name__icontains=search)
        )

    if status == "active":
        queryset = queryset.filter(is_active=True)

    elif status == "archived":
        queryset = queryset.filter(is_active=False)

    page_obj = Paginator(
        queryset, 15
    ).get_page(request.GET.get("page"))

    model_name = model._meta.model_name

    return render(
        request,
        "dashboard/administrator/games/config_list.html",
        {
            "dashboard_role": "administrator",
            "active_page": kind,
            "page_title": title,
            "kind": kind,
            "page_obj": page_obj,
            "search": search,
            "status": status,
            "can_add": request.user.has_perm(
                f"games.add_{model_name}"
            ),
            "can_change": request.user.has_perm(
                f"games.change_{model_name}"
            ),
        },
    )


@never_cache
@login_required
@dashboard_role_required("administrator")
@require_http_methods(["GET", "POST"])
@transaction.atomic
def config_edit(request, kind, pk=None):

    model, form_class, _ = get_config(kind)

    check_permission(request.user, model, "view")

    editing = pk is not None

    check_permission(
        request.user,
        model,
        "change" if editing else "add",
    )

    instance = (
        get_object_or_404(
            model.objects.select_for_update(),
            pk=pk,
        )
        if editing
        else None
    )

    form = form_class(
        request.POST if request.method == "POST" else None,
        instance=instance,
    )

    if request.method == "POST" and form.is_valid():

        try:
            with transaction.atomic():

                saved = form.save()
                model_name = model._meta.model_name

                record_audit(
                    actor=request.user,
                    action=(
                        f"{model_name}_updated"
                        if editing
                        else f"{model_name}_created"
                    ),
                    target=saved,
                    description=f"Saved {saved}",
                )

        except IntegrityError:
            form.add_error(
                None,
                "A conflicting record already exists.",
            )

        else:
            messages.success(
                request,
                "Changes saved successfully.",
            )

            return management_success(
                request,
                reverse(
                    "dashboard:game_config_list",
                    args=[kind],
                ),
            )

    submit_url = reverse(
        (
            "dashboard:game_config_edit"
            if editing
            else "dashboard:game_config_add"
        ),
        args=[kind, pk] if editing else [kind],
    )

    action_title = "Edit" if editing else "Add"
    model_title = model._meta.verbose_name.title()

    return render_management_form(
        request,
        form=form,
        title=f"{action_title} {model_title}",
        submit_url=submit_url,
        fallback_template=(
            "dashboard/administrator/management/form.html"
        ),
        context={
            "dashboard_role": "administrator",
            "active_page": kind,
            "back_url": reverse(
                "dashboard:game_config_list",
                args=[kind],
            ),
        },
    )


@never_cache
@login_required
@dashboard_role_required("administrator")
@require_POST
@transaction.atomic
def config_status(request, kind, pk):

    model, _, _ = get_config(kind)

    check_permission(request.user, model, "view")
    check_permission(request.user, model, "change")

    instance = get_object_or_404(
        model.objects.select_for_update(),
        pk=pk,
    )

    action = request.POST.get("action")

    back_url = reverse(
        "dashboard:game_config_list",
        args=[kind],
    )

    if action not in {"archive", "restore"}:
        messages.error(request, "Invalid action.")
        return redirect(back_url)

    active = action == "restore"

    if instance.is_active == active:
        return redirect(back_url)

    if active and not instance.game.is_active:
        messages.error(
            request,
            "Restore the parent game first.",
        )
        return redirect(back_url)

    if action == "archive":

        if model is GameMode:

            in_use = (
                instance.team_size == instance.game.team_size
                or instance.teams.exists()
                or instance.events.exists()
                or PlayerGameProfile.objects.filter(
                    preferred_mode=instance
                ).exists()
            )

        else:

            in_use = (
                instance.recruiters.exists()
                or TeamMembership.objects.filter(
                    role=instance
                ).exists()
                or PlayerGameProfile.objects.filter(
                    roles=instance
                ).exists()
            )

        if in_use:
            messages.error(
                request,
                "This record is currently assigned "
                "and cannot be archived.",
            )

            return redirect(back_url)

    instance.is_active = active
    instance.save(update_fields=["is_active"])

    record_audit(
        actor=request.user,
        action=f"{model._meta.model_name}_{action}",
        target=instance,
        description=f"{action.title()}: {instance}",
    )

    messages.success(
        request,
        "Status updated successfully.",
    )

    return redirect(back_url)