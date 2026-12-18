"""List projections shared by the dashboard, detail drawers and exports."""
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone

from apps.accounts.models import EmailVerification
from apps.moderation.models import TeamBan, UserBan
from .statistics import past_end_date

COLUMNS = {
    "users": ("Account", "Email", "Roles", "Status"),
    "teams": ("Team", "Game", "Captain", "Status"),
    "groups": ("Role", "Members", "Permissions", "Status"),
    "applications": ("Applicant", "Reason", "Experience", "Decision"),
    "tournaments": ("Tournament", "Game", "Organizer", "Phase"),
    "entries": ("Team", "Tournament", "Review note", "Status"),
    "matches": ("Match", "Tournament", "Score", "Review"),
    "user-bans": ("User", "Reason", "Expires", "Status"),
    "team-bans": ("Team", "Reason", "Expires", "Status"),
    "warnings": ("Recipient", "Reason", "Issued by", "Issued at"),
    "notifications": ("Announcement", "Sent by", "Message", "Sent at"),
    "audit": ("Action", "Actor", "Details", "Time"),
    "reports": ("Subject", "Reporter", "Details", "Status"),
}
LABELS = {
    "escalate": "Escalate to administrator",
    "logout": "Sign out all sessions", "reset": "Send password reset",
    "revoke_organizer": "Remove organizer role", "warn": "Issue warning",
    "groups": "Manage roles", "permissions": "Custom permissions",
    "remove": "Remove member", "disband": "Disband team", "cancel": "Cancel tournament",
    "pause_recruitment": "Pause recruitment", "disqualify": "Disqualify entry",
    "resolve": "Resolve dispute", "send": "Send announcement", "ban": "Issue ban",
    "unban": "Lift ban", "deactivate": "Deactivate account", "dismiss": "Dismiss report",
    "close": "Resolve report", "review": "Review application",
}
ACTION_FEEDBACK = {
    "add": "Record created.", "edit": "Changes saved.",
    "activate": "Account activated.", "deactivate": "Account deactivated.",
    "logout": "Account sessions ended.", "reset": "Password reset requested.",
    "groups": "Account roles updated.", "permissions": "Account permissions updated.",
    "revoke_organizer": "Organizer role removed.", "warn": "Warning issued.",
    "ban": "Ban issued.", "unban": "Ban lifted.", "review": "Application reviewed.",
    "remove": "Member removed from the team.", "disband": "Team disbanded.",
    "pause_recruitment": "Team recruitment paused.", "transfer": "Ownership transferred.",
    "suspend": "Tournament suspended.", "resume": "Tournament resumed.",
    "cancel": "Tournament cancelled.", "disqualify": "Entry disqualified.",
    "resolve": "Match dispute resolved.", "close": "Report resolved.",
    "dismiss": "Report dismissed.", "escalate": "Report escalated to an administrator.",
    "send": "Announcement submitted.",
}

RESTRICTED = {
    ("users", "deactivate"): "suspend_account", ("users", "activate"): "suspend_account",
    ("users", "reset"): "send_reset", ("users", "logout"): "end_sessions",
    ("teams", "disband"): "disband_team", ("tournaments", "cancel"): "cancel_event",
    ("matches", "resolve"): "resolve_dispute",
}


def can_act(actor, section, action):
    code = RESTRICTED.get((section, action))
    return not code or actor.has_perm("dashboard." + code)


def optimize(qs, section):
    if section == "users":
        return qs.select_related("profile").prefetch_related("groups").annotate(
            banned=Exists(UserBan.objects.active().filter(user_id=OuterRef("pk"))),
            verified=Exists(EmailVerification.objects.filter(
                user_id=OuterRef("pk"), email=OuterRef("email"), verified_at__isnull=False)),
            team_count=Count("teams", distinct=True),
        )
    if section == "teams":
        bans = TeamBan.objects.active().filter(team_id=OuterRef("pk"))
        return qs.select_related("game", "captain", "game_mode").annotate(
            banned=Exists(bans), disbanded=Exists(bans.filter(disbanded=True)),
            roster_count=Count("members", distinct=True))
    if section in {"applications", "user-bans"}:
        return qs.select_related("user").prefetch_related("user__groups")
    if section == "groups":
        return qs.annotate(users_count=Count("user", distinct=True), perms_count=Count("permissions", distinct=True))
    joins = {
        "entries": ("team", "tournament"), "matches": ("tournament", "left__team", "right__team"),
        "applications": ("user",), "reports": ("reporter", "reviewer"),
        "tournaments": ("game", "game_mode", "organizer"),
        "user-bans": ("user",), "team-bans": ("team",), "warnings": ("user", "team", "issued_by"),
    }
    if section == "tournaments":
        qs = qs.annotate(accepted=Count("registrations", filter=Q(registrations__status="accepted")))
    return qs.select_related(*joins[section]) if section in joins else qs


def filters(section, model):
    if section in {"applications", "reports", "entries", "tournaments"}:
        choices = {key: (label, Q(status=key)) for key, label in model._meta.get_field("status").choices}
        if section == "tournaments":
            choices["overdue"] = ("Past scheduled end", past_end_date())
            choices["readiness"] = ("Readiness alerts", Q())
            choices["suspended"] = ("Suspended", Q(is_suspended=True))
            choices["ongoing"] = ("Live", Q(status="ongoing", is_suspended=False))
        return choices
    if section == "warnings":
        return {"today": ("Today", Q(created_at__date=timezone.localdate()))}
    if section in {"user-bans", "team-bans"}:
        active = Q(revoked_at=None) & (Q(expires_at=None) | Q(expires_at__gt=timezone.now()))
        return {"active": ("Active", active), "ended": ("Ended", ~active)}
    return {
        "users": {
            "active": ("Active", Q(is_active=True, banned=False)),
            "inactive": ("Deactivated", Q(is_active=False, banned=False)),
            "verified": ("Verified", Q(verified=True)), "unverified": ("Unverified", Q(verified=False)),
            "banned": ("Banned", Q(banned=True)),
            "enabled_player": ("Enabled players", Q(groups__name="Player", is_active=True)),
            "enabled_organizer": ("Enabled organizers", Q(groups__name="Organizers", is_active=True)),
            "enabled_moderator": ("Enabled moderators", Q(groups__name="Moderator", is_active=True)),
            "enabled_admin": ("Enabled administrators", Q(is_active=True) & (
                Q(is_superuser=True) | Q(groups__name="Administrator")
            )),
            "player": ("Players", Q(groups__name="Player")),
            "organizer": ("Organizers", Q(groups__name="Organizers")),
            "moderator": ("Moderators", Q(groups__name="Moderator")),
            "admin": ("Administrators", Q(is_superuser=True) | Q(groups__name="Administrator")),
        },
        "teams": {"active": ("Active", Q(banned=False)), "banned": ("Banned", Q(banned=True)),
                  "recruiting": ("Recruiting", Q(is_recruiting=True, banned=False))},
        "matches": {"disputed": ("Disputed", Q(reviewer=None) & ~Q(dispute="")),
                    "pending": ("Pending", Q(reviewer=None, dispute="")),
                    "final": ("Finalized", Q(reviewer__isnull=False))},
    }.get(section, {})


def record_actions(section, actions):
    return [{"key": key, "label": LABELS.get(key, key.replace("_", " ").capitalize()),
             "danger": key in {"ban", "disband", "cancel", "remove", "deactivate", "disqualify",
                               "suspend", "revoke_organizer", "dismiss", "logout"}}
            for key in actions]
