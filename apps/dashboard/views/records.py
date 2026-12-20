from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from apps.moderation.models import Warning, UserBan, TeamBan
from apps.tournaments.models import TournamentRegistration
from apps.tournaments.services import checklist
from ..management_forms import ReportForm
from ..models import AuditLog
from ..permissions import dashboard_role_required, get_dashboard_role
from ..services.spaces import limit_management
from ..services.reports import recent_reports, report_target, submit_report
from ..services.records import COLUMNS, optimize, record_actions
from ..services.workspace import events, health
from .management import available_actions, get_module, model_permission, check_permission, row_data


@never_cache
@login_required
@require_GET
@dashboard_role_required("administrator", "moderator")
def record(request, section, pk):
    if section not in COLUMNS:
        raise Http404
    limited = limit_management(request, section)
    model, title, _ = get_module(section)
    user = request.user
    check_permission(user, model_permission(model, "view"))
    qs = model.objects.all()
    if section == "notifications":
        qs = AuditLog.objects.filter(action="announcement_sent")
    if section == "tournaments":
        qs = events(qs)
    item = get_object_or_404(optimize(qs, section), pk=pk)
    data = {
        "dashboard_role": get_dashboard_role(user), "active_page": section, "page_title": title,
        "section": section, "item": item, "drawer": bool(request.headers.get("X-Drawer")), "limited": limited,
        "fields": zip(("Player", "Teams", "Roles", "Status") if limited and section == "users" else COLUMNS[section],
                      row_data(section, item, limited)),
        "actions": record_actions(section, available_actions(section, item, user, limited)),
    }
    if section == "reports" and not limited and item.status == "escalated":
        data["escalation"] = AuditLog.objects.filter(
            action="report_escalated", target_type=item._meta.label_lower, target_id=str(pk)
        ).first()
    if section == "entries":
        if not limited and user.has_perm("accounts.view_user"):
            data["lineup"] = item.lineup.select_related("player")
    if section == "users":
        if user.has_perm("teams.view_team"):
            data["teams"] = item.teams.select_related("game")[:12]
        if not limited and user.has_perm("tournaments.view_tournamentregistration"):
            data["entries"] = TournamentRegistration.objects.filter(lineup__player=item).select_related(
                "tournament", "team").order_by("-tournament__start_date")[:8]
    if section == "teams":
        if not limited and user.has_perm("accounts.view_user"):
            data["members"] = item.roster.select_related("user", "role")
            data["requests"] = item.requests.filter(status="pending").select_related("user")[:12]
        if not limited and user.has_perm("tournaments.view_tournamentregistration"):
            data["entries"] = item.registrations.select_related("tournament", "team").order_by("-tournament__start_date")[:10]
    if section in {"teams", "users"}:
        target = {"user" if section == "users" else "team": item}
        if user.has_perm("moderation.view_warning"):
            data["warnings"] = Warning.objects.filter(**target).order_by("-created_at")[:5]
        bans = UserBan if section == "users" else TeamBan
        if user.has_perm(model_permission(bans, "view")):
            data["bans"] = bans.objects.filter(**target)[:5]
    if section == "tournaments":
        data["health"] = health(item)
        if item.status in {"open", "closed"} and user.has_perm("tournaments.view_tournamentregistration"):
            data["checks"] = checklist(item)
        if not limited and user.has_perm("tournaments.view_tournamentregistration"):
            data["entries"] = item.registrations.select_related("team", "tournament")[:32]
        if user.has_perm("tournaments.view_contest"):
            data["matches"] = item.contests.select_related("left__team", "right__team")[:32]
        if user.has_perm("dashboard.view_auditlog"):
            data["history"] = AuditLog.objects.filter(target_type=item._meta.label_lower, target_id=str(pk))[:5]
    template = "dashboard/record.html" if request.headers.get("X-Drawer") else "dashboard/record_page.html"
    return render(request, template, data)


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
@dashboard_role_required("player", "organizer", "administrator", "moderator")
def report(request, kind=None, target_id=None):
    fragment = request.headers.get("X-Report")
    if target_id is not None and target_id > 2**63 - 1:
        raise Http404
    target = report_target(request.user, kind, target_id) if kind else None
    form = ReportForm(request.POST if request.method == "POST" else None, targeted=bool(target))
    if request.method == "POST" and form.is_valid():
        item = submit_report(request.user, form, target)
        receipt = f"Report #{item.pk} received. Our moderation team will review it."
        if fragment == "form":
            return JsonResponse({"receipt": receipt}, status=201)
        messages.success(request, receipt)
        return redirect("dashboard:report")
    if fragment == "form":
        return render(request, "dashboard/includes/report_form.html", {"target": target, "form": form})
    reports = recent_reports(request.user)
    ticket = request.GET.get("ticket", "")
    selected = reports.filter(pk=int(ticket)).first() if ticket.isascii() and ticket.isdigit() and len(ticket) <= 18 else None
    if fragment in {"history", "hub"}:
        return render(request, "dashboard/includes/report_rows.html", {
            "reports": [selected] if selected else reports[:5 if fragment == "hub" else 15],
            "selected": selected,
        })
    return render(request, "dashboard/report.html", {
        "form": form, "target": target, "page_title": "My reports", "active_page": "my-reports",
        "dashboard_role": get_dashboard_role(request.user),
        "reports": [selected] if selected else reports[:15], "selected": selected,
    })
