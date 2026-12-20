from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET

from apps.accounts.models import User
from apps.teams.models import Team
from apps.moderation.models import TeamBan, UserBan, Warning
from apps.tournaments.models import Contest
from ..models import AuditLog, Report
from ..permissions import dashboard_role_required
from ..services.workspace import link, metric, readable_log


@never_cache
@login_required
@require_GET
@dashboard_role_required("moderator")
def moderator(request):
    user = request.user
    cards = []
    data = {}
    if user.has_perm("accounts.view_user"):
        data["user_count"] = User.objects.count()
    if user.has_perm("teams.view_team"):
        data["team_count"] = Team.objects.count()
    if user.has_perm("dashboard.view_report"):
        reports = Report.objects.filter(status="open").order_by("created_at")
        cards.append(metric("Open reports", reports.count(), "flag", link("reports", "open"), tone="gold"))
        data["reports"] = reports[:6]
        data["reviewed"] = Report.objects.filter(reviewer=user).values("status").annotate(
            total=Count("pk")
        ).order_by("status")
    if user.has_perm("tournaments.view_contest"):
        disputed = Contest.objects.filter(reviewer=None).exclude(dispute="")
        cards.append(metric("Match disputes", disputed.count(), "shield-exclamation",
                            link("matches", "disputed"), tone="red"))
        data["review_time"] = timezone.now()
        data["disputes"] = disputed.select_related("tournament", "left__team", "right__team").order_by(
            "tournament__end_date", "pk"
        )[:6]
    bans = []
    for model, section in [(UserBan, "user-bans"), (TeamBan, "team-bans")]:
        if user.has_perm("moderation.view_" + model._meta.model_name):
            bans.append((section, model.objects.active().count()))
    if bans:
        cards.append(metric("Active bans", sum(n for _, n in bans), "ban", link(bans[0][0], "active"),
                            " · ".join(f"{n} {key.split('-')[0]}s" for key, n in bans)))
    if user.has_perm("moderation.view_warning"):
        count = Warning.objects.filter(created_at__date=timezone.localdate()).count()
        cards.append(metric("Warnings today", count, "exclamation-triangle", link("warnings", "today"), tone="blue"))
    logs = AuditLog.objects.filter(actor=user, action__in=[
        "user_banned", "team_banned", "warning_issued", "match_dispute_resolved",
        "report_resolved", "report_dismissed", "report_escalated",
    ])[:10]
    return render(request, "dashboard/moderator.html", {
        "page_title": "Moderation center", "active_page": "moderator",
        "dashboard_role": "moderator", "cards": cards, "history": readable_log(logs), **data,
    })


@never_cache
@login_required
@require_GET
@dashboard_role_required("captain")
def captain(request):
    owned = request.user.led_teams.select_related("game", "game_mode").order_by("name")
    key = request.GET.get("team")
    if key:
        team = get_object_or_404(owned, slug=key)
        request.session["arena_team"] = team.slug
    else:
        key = request.session.get("arena_team")
        team = (owned.filter(slug=key).first() if key else None) or owned.first()
    if not team:
        raise PermissionDenied
    requests = team.requests.filter(status="pending").select_related("user__profile", "user__player_card", "team").order_by("created_at")
    entries = team.registrations.select_related("tournament").filter(
        tournament__status__in=["open", "closed", "ongoing"],
        status__in=["accepted", "pending", "waitlist"],
    ).order_by("tournament__start_date")
    roster = list(team.roster.select_related("user__profile", "user__player_card", "role").order_by("joined_at"))
    counts = requests.aggregate(joins=Count("pk", filter=Q(kind="join")), invites=Count("pk", filter=Q(kind="invite")))
    return render(request, "dashboard/captain.html", {
        "page_title": "Team management", "active_page": "captain", "dashboard_role": "captain",
        "team": team, "owned": owned, "roster": roster, "requests": requests,
        "entries": entries, "banned": team.bans.active().exists(),
        "cards": [
            metric("Roster", f"{len(roster)}/{team.roster_limit}", "people", "#roster", "Including reserve slots"),
            metric("Join requests", counts["joins"], "person-plus", "#requests", tone="gold"),
            metric("Invitations sent", counts["invites"], "envelope", "#requests", tone="blue"),
            metric("Active entries", entries.count(), "trophy", "#entries", tone="green"),
        ],
    })
