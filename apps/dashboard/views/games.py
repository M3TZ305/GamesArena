from django.contrib import messages
from django.contrib.auth.decorators import (
    login_required,
    permission_required,
)
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count
from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import (
    require_GET,
    require_http_methods,
    require_POST,
)

from apps.games.catalog import MODES
from apps.games.models import Game

from ..forms import DashboardGameForm
from ..permissions import dashboard_role_required
from ..services.audit import record_audit
from ..services.management import (
    management_success,
    render_management_form,
)


@never_cache
@login_required
@dashboard_role_required("administrator")
@permission_required("games.view_game", raise_exception=True)
@require_GET
def game_list(request):
    games = Game.objects.annotate(
        team_count=Count("teams", distinct=True),
        tournament_count=Count("tournaments", distinct=True),
    ).order_by("name")

    search = request.GET.get("q", "").strip()[:100]
    status = request.GET.get("status", "")
    category = request.GET.get("category", "")

    if search:
        games = games.filter(name__icontains=search)

    if status == "active":
        games = games.filter(is_active=True)

    elif status == "archived":
        games = games.filter(is_active=False)

    if category in Game.Genre.values:
        games = games.filter(category=category)

    page_obj = Paginator(
        games, 10
    ).get_page(request.GET.get("page"))

    return render(
        request,
        "dashboard/administrator/games/list.html",
        {
            "dashboard_role": "administrator",
            "active_page": "games",
            "page_title": "Games Management",
            "page_obj": page_obj,
            "search": search,
            "status": status,
            "category": category,
            "categories": Game.Genre.choices,
            "total_games": Game.objects.count(),
            "active_games": Game.objects.filter(
                is_active=True
            ).count(),
            "archived_games": Game.objects.filter(
                is_active=False
            ).count(),
        },
    )


@never_cache
@login_required
@dashboard_role_required("administrator")
@permission_required("games.view_game", raise_exception=True)
@require_http_methods(["GET", "POST"])
@transaction.atomic
def game_edit(request, pk=None):

    editing = pk is not None

    permission = (
        "games.change_game"
        if editing
        else "games.add_game"
    )

    if not request.user.has_perm(permission):
        raise PermissionDenied

    game = (
        get_object_or_404(
            Game.objects.select_for_update(),
            pk=pk,
        )
        if editing
        else None
    )

    form = DashboardGameForm(
        request.POST if request.method == "POST" else None,
        request.FILES if request.method == "POST" else None,
        instance=game,
    )

    if request.method == "POST" and form.is_valid():

        try:
            with transaction.atomic():

                saved_game = form.save()
                if not editing:
                    size = saved_game.team_size
                    label = MODES.get(saved_game.slug, {}).get(size, f"{size}v{size}")
                    saved_game.modes.create(team_size=size, name=label)

                record_audit(
                    actor=request.user,
                    action=(
                        "game_updated"
                        if editing
                        else "game_created"
                    ),
                    target=saved_game,
                    description=f"Saved game: {saved_game.name}",
                )

        except IntegrityError:
            form.add_error(
                None,
                "Unable to save. Check for duplicate values.",
            )

        else:
            messages.success(
                request,
                "Game saved successfully.",
            )

            return management_success(
                request,
                "dashboard:game_list",
            )

    return render_management_form(
        request,
        form=form,
        title="Edit Game" if editing else "Add Game",
        submit_url=(
            reverse("dashboard:game_edit", args=[pk])
            if editing
            else reverse("dashboard:game_add")
        ),
        fallback_template=(
            "dashboard/administrator/games/form.html"
        ),
        context={
            "dashboard_role": "administrator",
            "active_page": "games",
            "game": game,
        },
    )


@never_cache
@login_required
@dashboard_role_required("administrator")
@permission_required("games.view_game", raise_exception=True)
@permission_required("games.change_game", raise_exception=True)
@require_POST
@transaction.atomic
def game_status(request, pk):

    game = get_object_or_404(
        Game.objects.select_for_update(),
        pk=pk,
    )

    action = request.POST.get("action")

    if action not in {"archive", "restore"}:
        messages.error(request, "Invalid action.")
        return redirect("dashboard:game_list")

    new_status = action == "restore"

    if game.is_active == new_status:
        return redirect("dashboard:game_list")

    if action == "archive" and game.tournaments.filter(
        status__in=["open", "closed", "ongoing"],
    ).exists():

        messages.error(
            request,
            "Finish or cancel active tournaments before "
            "archiving this game.",
        )

        return redirect("dashboard:game_list")

    game.is_active = new_status
    game.save(update_fields=["is_active"])

    record_audit(
        actor=request.user,
        action=(
            "game_restored"
            if new_status
            else "game_archived"
        ),
        target=game,
        description=f"{action.title()}: {game.name}",
    )

    messages.success(
        request,
        f"{game.name} status updated successfully.",
    )

    return redirect("dashboard:game_list")