import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.http import Http404, HttpResponse
from django.utils import timezone
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import (
    require_GET,
    require_http_methods,
)

from apps.accounts.forms import OrganizerReviewForm
from apps.accounts.models import (
    OrganizerApplication,
    User,
)
from apps.accounts.services import review_organizer_application
from apps.moderation.models import UserBan, TeamBan, Warning
from apps.moderation.services import (
    active_user_ban,
    active_team_ban,
    revoke_ban,
)
from apps.notifications.models import Notification
from apps.teams.models import Team
from apps.tournaments.models import (
    Tournament,
    TournamentRegistration,
    Contest,
)

from .. import management_forms as forms
from ..models import AuditLog, PlatformSettings, Report
from ..services.records import ACTION_FEEDBACK, COLUMNS, LABELS, can_act, filters, optimize, record_actions
from ..permissions import (
    get_dashboard_role,
    dashboard_role_required,
    require_user_management,
)
from ..services import actions, workspace
from ..services.reports import notify_reporter
from ..services.spaces import limit_management, MODERATION_ACTIONS, moderation_mode
from ..services.management import (
    render_management_form,
    management_success,
)
from ..services.platform import get_platform_settings


MODULES = {
    "reports": (Report, "Reports", ("subject", "details", "reporter__username")),
    "users": (
        User,
        "Users",
        ("username", "email", "first_name", "last_name"),
    ),
    "groups": (
        Group,
        "Roles & Permissions",
        ("name",),
    ),
    "applications": (
        OrganizerApplication,
        "Organizer Applications",
        ("user__username", "status"),
    ),
    "teams": (
        Team,
        "Teams",
        ("name", "tag", "game__name"),
    ),
    "tournaments": (
        Tournament,
        "Tournaments",
        ("title", "status"),
    ),
    "entries": (
        TournamentRegistration,
        "Tournament Registrations",
        ("team__name", "tournament__title", "status"),
    ),
    "matches": (
        Contest,
        "Matches",
        ("tournament__title", "left__team__name", "right__team__name"),
    ),
    "user-bans": (
        UserBan,
        "User Bans",
        ("user__username", "reason"),
    ),
    "team-bans": (
        TeamBan,
        "Team Bans",
        ("team__name", "reason"),
    ),
    "warnings": (
        Warning,
        "Warnings",
        ("reason", "user__username", "team__name"),
    ),
    "notifications": (
        Notification,
        "Announcements",
        ("title", "recipient__username"),
    ),
    "audit": (
        AuditLog,
        "Audit Logs",
        ("actor_username", "action", "description"),
    ),
    "settings": (
        PlatformSettings,
        "Platform Settings",
        (),
    ),
}


def model_permission(model, action):
    return (
        f"{model._meta.app_label}."
        f"{action}_{model._meta.model_name}"
    )


def action_permissions(section, action, model):

    custom = {
        ("users", "ban"): "moderation.add_userban",
        ("users", "unban"): "moderation.change_userban",
        ("users", "warn"): "moderation.add_warning",
        ("users", "revoke_organizer"): (
            "accounts.review_organizer_application"
        ),
        ("teams", "ban"): "moderation.add_teamban",
        ("teams", "disband"): "moderation.add_teamban",
        ("teams", "unban"): "moderation.change_teamban",
        ("teams", "warn"): "moderation.add_warning",
        ("applications", "review"): (
            "accounts.review_organizer_application"
        ),
        ("notifications", "send"): (
            "notifications.add_notification"
        ),
    }

    return custom.get(
        (section, action),
        model_permission(
            model,
            "add" if action == "add" else "change",
        ),
    )


def get_module(section):
    if section not in MODULES:
        raise Http404

    return MODULES[section]


def check_permission(user, permission):
    if not user.has_perm(permission):
        raise PermissionDenied


def account_status(user, limited=False):
    if user.banned:
        return "Banned"
    if user.is_active:
        return "Active"
    if limited:
        return "Inactive"
    return "Deactivated" if user.verified else "Unverified"


def team_ban(item):
    if hasattr(item, "banned"):
        return item if item.banned else None
    return active_team_ban(item)


def available_actions(section, item, actor, limited=False):

    choices = []

    if section == "users":

        try:
            require_user_management(actor, item)
        except PermissionDenied:
            return []

        banned = item.banned if hasattr(item, "banned") else active_user_ban(item)
        choices = [
            "edit", "logout", "warn",
            "activate" if not item.is_active else "deactivate",
            "unban" if banned else "ban",
        ]

        if item.is_active and not banned and getattr(item, "verified", True):
            choices.append("reset")
        if any(g.name == "Organizers" for g in item.groups.all()):
            choices.append("revoke_organizer")

        if actor.is_superuser and not item.is_superuser:
            choices += ["groups", "permissions"]

        if item.is_superuser:
            choices = [
                action for action in choices
                if action not in {"ban", "deactivate"}
            ]

    elif section == "reports" and item.reporter_id != actor.pk:
        if item.status == "open":
            choices = ["close", "dismiss"]
            if limited:
                choices.append("escalate")
        elif item.status == "escalated" and not limited:
            choices = ["close", "dismiss"]
    elif section == "groups" and actor.is_superuser:
        choices = ["edit"]

    elif section == "applications" and item.status == "pending":
        try:
            require_user_management(actor, item.user)
        except PermissionDenied:
            return []
        choices = ["review"]

    elif section == "teams":
        choices = ["edit", "warn", "transfer", "remove"]

        ban = team_ban(item)

        if ban:
            if not ban.disbanded:
                choices.append("unban")
        else:
            choices.append("ban")
            if actor.has_perm("dashboard.permanent_ban"):
                choices.append("disband")
            if item.is_recruiting:
                choices.append("pause_recruitment")

    elif section == "tournaments":

        if item.status not in {"completed", "cancelled"}:
            choices = [
                "edit", "cancel", "transfer",
                "resume" if item.is_suspended else "suspend",
            ]

    elif section == "entries":
        if (
            item.status in {"accepted", "pending", "waitlist"}
            and item.tournament.status in {"draft", "open", "closed"}
        ):
            choices = ["disqualify"]

    elif section == "matches":

        if (
            item.dispute
            and not item.reviewer_id
            and item.reporter_id and not item.tournament.is_suspended
            and item.tournament.status == "ongoing"
        ):
            choices = ["resolve"]

    elif section in {"user-bans", "team-bans"}:

        if item.is_active and not getattr(item, "disbanded", False):

            if section == "user-bans":
                try:
                    require_user_management(actor, item.user)
                except PermissionDenied:
                    return []

            choices = ["unban"]

    if limited:
        choices = [key for key in choices if key in MODERATION_ACTIONS[section]]
    model, _, _ = get_module(section)

    return [
        action for action in choices
        if can_act(actor, section, action) and actor.has_perm(
            action_permissions(section, action, model)
        )
    ]


def row_data(section, item, limited=False):
    if section == "reports":
        return (item.subject, item.reporter.username, item.details, item.get_status_display())

    if section == "users":
        return (
            item.username,
            item.team_count if limited else item.email,
            ", ".join(
                g.name for g in item.groups.all()
            ),
            account_status(item, limited),
        )

    if section == "groups":
        return (
            item.name,
            f"{item.users_count} users",
            f"{item.perms_count} permissions",
            "Active",
        )

    if section == "applications":
        return (
            item.user.username,
            item.reason,
            item.experience,
            item.get_status_display(),
        )

    if section == "teams":
        ban = team_ban(item)

        status = (
            "Disbanded" if ban.disbanded else "Banned"
        ) if ban else "Active"

        return (
            item.name,
            item.game.name,
            f"Captain: {item.captain.username}",
            status,
        )

    if section == "tournaments":
        return (
            item.title,
            item.game.name,
            item.organizer.username,
            "Suspended" if item.is_suspended else item.get_status_display(),
        )

    if section == "entries":
        return (
            item.team.name,
            item.tournament.title,
            item.rejection_reason,
            item.get_status_display(),
        )

    if section == "matches":
        return (
            f"{item.left.team} vs {item.right.team}",
            item.tournament.title,
            f"{item.left_score} - {item.right_score}" if item.left_score is not None else "Awaiting score",
            (
                "Finalized" if item.reviewer_id
                else "Disputed" if item.dispute
                else "Pending"
            ),
        )

    if section in {"user-bans", "team-bans"}:
        return (
            str(item),
            item.reason,
            str(item.expires_at or "Permanent"),
            item.status,
        )

    if section == "warnings":
        return (
            str(item),
            item.reason,
            str(item.issued_by or ""),
            str(item.created_at),
        )

    if section == "notifications":
        return (
            "Announcement Sent",
            item.actor_username,
            item.description,
            str(item.created_at),
        )

    if section == "audit":
        return (
            item.action,
            item.actor_username,
            item.description,
            str(item.created_at),
        )

    return ("", "", "", "")


@never_cache
@login_required
@dashboard_role_required("administrator", "moderator")
@require_GET
def management_list(request, section):
    if section == "notifications" and not request.GET.get("history") and request.GET.get("export") != "csv":
        if request.user.has_perms(["notifications.view_notification", "notifications.add_notification"]):
            from .announcements import center
            return center(request)


    model, title, fields = get_module(section)
    limited = limit_management(request, section)
    if limited and section == "users":
        fields = ("username",)
        title = "Players"

    check_permission(
        request.user,
        model_permission(model, "view"),
    )

    if section == "settings":
        return management_action(
            request,
            section,
            1,
            "edit",
        )

    queryset = model.objects.all().order_by("-pk")

    if section == "notifications":
        queryset = AuditLog.objects.filter(
            action="announcement_sent"
        ).order_by("-pk")
        fields = ("description", "actor_username")

    search = request.GET.get("q", "").strip()[:100]

    if search and fields:

        query = Q()

        for field in fields:
            query |= Q(**{f"{field}__icontains": search})

        queryset = queryset.filter(query)

    game_options = None
    game_id = request.GET.get("game", "")
    if section in {"teams", "tournaments"}:
        from apps.games.models import Game
        game_options = Game.objects.order_by("name").values("pk", "name")
        if game_id.isdecimal() and len(game_id) < 19:
            queryset = queryset.filter(game_id=int(game_id))
    options = filters(section, model)
    if limited and section == "users":
        options.pop("verified")
        options.pop("unverified")
        options["inactive"] = ("Inactive", options["inactive"][1])
    selected = request.GET.get("status", "")
    queryset = optimize(queryset, section)
    if section == "tournaments" and selected == "readiness":
        queryset = queryset.filter(pk__in=workspace.readiness().values("pk"))
    if selected in options:
        queryset = queryset.filter(options[selected][1]).distinct()
    if request.GET.get("export") == "csv":
        check_permission(request.user, "dashboard.export_records")
        response = HttpResponse(content_type="text/csv; charset=utf-8")
        response["Content-Disposition"] = f'attachment; filename="{section}.csv"'
        response.write("\ufeff")
        writer = csv.writer(response)
        writer.writerow(("ID", *COLUMNS[section]))
        for item in queryset.iterator(chunk_size=200):
            cells = [str(v) if v is not None else "" for v in row_data(section, item)]
            writer.writerow([item.pk, *[("'" + v if v.lstrip().startswith(("=", "+", "-", "@")) else v) for v in cells]])
        actions.audit(request.user, "export_records", None, section)
        return response

    page_obj = Paginator(
        queryset, 15
    ).get_page(request.GET.get("page"))

    highlights = []
    if section == "tournaments" and not search and not selected and page_obj.number == 1:
        highlights = workspace.prepare(Tournament.objects.filter(status="ongoing", is_suspended=False)[:3])
    rows = [
        {
            "pk": item.pk,
            "values": row_data(section, item, limited),
            "item": item,
            "actions": record_actions(section, available_actions(section, item, request.user, limited)),
        }
        for item in page_obj
    ]

    add_action = ""

    if section == "users":
        add_action = "add"

    elif section == "groups" and request.user.is_superuser:
        add_action = "add"

    elif section == "notifications":
        add_action = "send"

    if limited:
        add_action = ""
    if add_action and not request.user.has_perm(
        action_permissions(section, add_action, model)
    ):
        add_action = ""

    return render(
        request,
        "dashboard/administrator/management/list.html",
        {
            "dashboard_role": get_dashboard_role(request.user),
            "active_page": section,
            "page_title": title,
            "section": section,
            "rows": rows,
            "highlights": highlights,
            "columns": ("Player", "Teams", "Roles", "Status") if limited and section == "users" else COLUMNS[section],
            "limited": limited,
            "game_options": game_options,
            "selected": selected,
            "options": [(key, value[0]) for key, value in options.items()],
            "page_obj": page_obj,
            "search": search,
            "add_action": add_action,
        },
    )


def build_form(request, section, action, item):

    data = request.POST if request.method == "POST" else None
    files = request.FILES if request.method == "POST" else None

    if section == "users":

        if action == "add":
            return forms.CreateUserForm(data)

        if action == "edit":
            return forms.UserEditForm(data, instance=item)

        if action == "groups":
            return forms.UserGroupsForm(data, instance=item)

        if action == "permissions":
            return forms.PermissionOverrideForm(data)

    if section == "groups":
        return forms.GroupForm(data, instance=item)

    if section == "applications":
        return OrganizerReviewForm(data)

    if section == "teams":

        if action == "edit":
            return forms.TeamEditForm(
                data, files, instance=item
            )

        if action in {"transfer", "remove"}:
            return forms.TeamMemberForm(data, team=item)

    if section == "tournaments":

        if action == "edit":
            return forms.TournamentEditForm(
                data, files, instance=item
            )

        if action == "transfer":
            return forms.TransferOrganizerForm(data)

    if section == "matches":
        return forms.MatchResultForm(data)

    if section == "settings":
        return forms.PlatformSettingsForm(
            data, instance=item
        )

    if action == "ban":
        form = forms.BanForm(data)
        form.fields["duration"].choices = [
            (key, label) for key, label in form.fields["duration"].choices
            if (key != "permanent" or request.user.has_perm("dashboard.permanent_ban"))
            and (not moderation_mode(request) or key in {"24h", "7d"})
        ]
        if moderation_mode(request):
            form.fields["duration"].initial = "24h"
            form.fields.pop("expires_at", None)
        return form

    return forms.ReasonForm(data)


@sensitive_post_parameters()
@never_cache
@login_required
@dashboard_role_required("administrator", "moderator")
@require_http_methods(["GET", "POST"])
@transaction.atomic
def management_action(request, section, pk, action):
    if section == "notifications":
        if pk or action != "send":
            raise Http404
        from .announcements import compose
        return compose(request)


    model, title, _ = get_module(section)
    limited = limit_management(request, section, action)

    check_permission(
        request.user,
        model_permission(model, "view"),
    )

    check_permission(
        request.user,
        action_permissions(section, action, model),
    )

    actor = request.user

    if section == "settings":

        if action != "edit" or pk != 1:
            raise Http404

        item = get_platform_settings()

        if item._state.adding is False:
            item = PlatformSettings.objects.select_for_update().get(pk=1)

    elif (
        section in {"users", "groups"}
        and pk == 0
        and action == "add"
    ):
        if section == "groups" and not actor.is_superuser:
            raise PermissionDenied

        item = None

    else:

        item = get_object_or_404(
            model.objects.select_for_update(),
            pk=pk,
        )

        if action not in available_actions(section, item, actor, limited):
            raise PermissionDenied

    before = actions.snapshot(section, item, action) if request.method == "POST" else {}
    form = build_form(request, section, action, item)
    form.audit_before = before
    if section == "reports":
        form.fields["reason"].label = "Internal escalation note" if action == "escalate" else "Response to reporter"

    if request.method == "POST" and form.is_valid():

        try:

            with transaction.atomic():

                if section == "users":
                    actions.user_action(
                        request, action, item, form
                    )

                elif section == "groups":

                    actions.require_superuser(actor)

                    saved = form.save()

                    actions.audit(
                        actor, "group_updated", saved, actions.change_note(form, section, saved, action)
                    )

                elif section == "applications":

                    require_user_management(actor, item.user)

                    saved = review_organizer_application(
                        item.pk,
                        actor,
                        form.cleaned_data["decision"],
                        form.cleaned_data["admin_note"],
                    )

                    actions.audit(
                        actor, "organizer_reviewed", saved
                    )

                elif section == "teams":
                    actions.team_action(
                        actor, action, item, form
                    )

                elif section == "tournaments":
                    actions.tournament_action(
                        actor, action, item, form
                    )

                elif section == "entries":
                    actions.disqualify_entry(
                        actor,
                        item,
                        form.cleaned_data["reason"],
                    )

                elif section == "matches":
                    actions.resolve_match(
                        actor,
                        item,
                        form.cleaned_data,
                    )

                elif section in {"user-bans", "team-bans"}:
                    revoke_ban(
                        actor,
                        item,
                        form.cleaned_data["reason"],
                    )

                elif section == "reports":
                    item.status = {"close": "resolved", "dismiss": "dismissed", "escalate": "escalated"}[action]
                    item.reviewer = actor
                    item.reviewed_at = timezone.now()
                    reason = form.cleaned_data["reason"]
                    item.response = "Sent to an administrator for review." if action == "escalate" else reason
                    item.save()
                    actions.audit(actor, "report_" + item.status, item, reason)
                    notify_reporter(item)
                elif section == "settings":
                    saved = form.save(commit=False)
                    saved.pk = 1
                    saved.save()

                    actions.audit(
                        actor,
                        "platform_settings_updated",
                        saved,
                        actions.change_note(form, section, saved, action),
                    )

                else:
                    raise PermissionDenied

        except ValidationError as error:
            form.add_error(None, error)

        except IntegrityError:
            form.add_error(
                None,
                "The change conflicts with an existing record.",
            )

        else:
            messages.success(
                request, ACTION_FEEDBACK.get(action, "Changes saved.")
            )

            return management_success(
                request,
                reverse(
                    "dashboard:management_list",
                    args=[section],
                ),
            )

    back_url = reverse(
        "dashboard:management_list",
        args=[section],
    )

    return render_management_form(
        request,
        form=form,
        title=f"{LABELS.get(action, action.title())} · {title}",
        submit_url=reverse(
            "dashboard:management_action",
            args=[section, pk, action],
        ),
        fallback_template=(
            "dashboard/administrator/management/form.html"
        ),
        context={
            "dashboard_role": get_dashboard_role(request.user),
            "active_page": section,
            "back_url": back_url,
            "target": item,
            "section": section,
            "operation": record_actions(section, [action])[0],
        },
    )
