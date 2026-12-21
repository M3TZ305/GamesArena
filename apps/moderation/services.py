from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from apps.dashboard.permissions import (
    get_dashboard_role,
    require_user_management,
)
from apps.dashboard.services.audit import record_audit
from apps.dashboard.services.platform import (
    get_platform_settings,
    get_support_email,
)
from apps.notifications.services.email import send_event_email
from apps.notifications.services.events import dispatch_notification
from apps.teams.models import Team

from .models import TeamBan, UserBan, Warning

User = get_user_model()


def active_user_ban(user):
    return UserBan.objects.active().filter(user=user).first()


def active_team_ban(team):
    return TeamBan.objects.active().filter(team=team).first()


def require_admin(actor, permission):
    if (
        get_dashboard_role(actor) not in {"administrator", "moderator"}
        or not actor.has_perm(permission)
    ):
        raise PermissionDenied


def validate_reason(reason):
    reason = reason.strip()

    if not reason or len(reason) > 500:
        raise ValidationError(
            "Enter a reason of up to 500 characters."
        )

    return reason


def get_expiration(duration, custom=None):
    platform = get_platform_settings()

    if duration == "default":
        return timezone.now() + timedelta(
            days=platform.default_ban_days
        )

    durations = {
        "24h": timedelta(hours=24),
        "7d": timedelta(days=7),
        "30d": timedelta(days=30),
    }

    if duration == "permanent":
        if not platform.permanent_bans_enabled:
            raise ValidationError("Permanent bans are disabled.")

        return None

    if duration == "custom":
        if not platform.custom_bans_enabled:
            raise ValidationError("Custom bans are disabled.")

        if not custom or custom <= timezone.now():
            raise ValidationError(
                "Choose a future expiration date."
            )

        return custom

    if duration not in durations:
        raise ValidationError("Invalid ban duration.")

    return timezone.now() + durations[duration]


def send_moderation_notice(user, title, message):
    dispatch_notification(
        recipient=user,
        title=title,
        message=message,
        mandatory=True,
        email_sender=send_event_email,
        email_args=(user, title, message),
    )


def ban_message(ban):
    expiration = (
        timezone.localtime(ban.expires_at).strftime(
            "%d %B %Y, %I:%M %p"
        )
        if ban.expires_at
        else "Permanent"
    )

    return (
        f"Reference: {ban.reference}\n"
        f"Reason: {ban.reason}\n"
        f"Expires: {expiration}\n"
        f"Contact support to appeal: {get_support_email()}"
    )


@transaction.atomic
def force_logout(user):
    User.objects.filter(pk=user.pk).update(
        session_version=F("session_version") + 1
    )


@transaction.atomic
def ban_user(actor, user, reason, duration, custom=None):

    require_admin(actor, "moderation.add_userban")
    check_duration(actor, duration)

    user = User.objects.select_for_update().get(pk=user.pk)

    require_user_management(actor, user)

    if user.is_superuser:
        raise PermissionDenied("Superusers cannot be banned.")

    if active_user_ban(user):
        raise ValidationError("This user is already banned.")

    ban = UserBan.objects.create(
        user=user,
        banned_by=actor,
        reason=validate_reason(reason),
        expires_at=get_expiration(duration, custom),
    )

    force_logout(user)

    record_audit(
        actor=actor,
        action="user_banned",
        target=user,
        description=ban_message(ban),
    )

    send_moderation_notice(
        user,
        "Account Suspended",
        ban_message(ban),
    )

    return ban


@transaction.atomic
def ban_team(
    actor,
    team,
    reason,
    duration,
    custom=None,
    disbanded=False,
):
    require_admin(actor, "moderation.add_teamban")
    check_duration(actor, duration)
    if disbanded and not actor.has_perm("dashboard.disband_team"):
        raise PermissionDenied

    team = Team.objects.select_for_update().get(pk=team.pk)

    if active_team_ban(team):
        raise ValidationError("This team is already banned.")

    ban = TeamBan.objects.create(
        team=team,
        banned_by=actor,
        reason=validate_reason(reason),
        expires_at=(
            None if disbanded
            else get_expiration(duration, custom)
        ),
        disbanded=disbanded,
    )

    team.is_recruiting = False
    team.save(update_fields=["is_recruiting"])

    team.requests.filter(status="pending").update(
        status="cancelled",
        responded_at=timezone.now(),
    )

    from apps.teams.models import Friendly
    from django.db.models import Q

    Friendly.objects.filter(
        Q(host=team) | Q(guest=team),
        starts__gte=timezone.now(),
        status__in=["pending", "accepted"],
    ).update(status="cancelled")

    record_audit(
        actor=actor,
        action="team_disbanded" if disbanded else "team_banned",
        target=team,
        description=ban_message(ban),
    )

    for member in team.members.all():
        send_moderation_notice(
            member,
            "Team Disbanded" if disbanded else "Team Suspended",
            f"{team.name}\n{ban_message(ban)}",
        )

    return ban


@transaction.atomic
def revoke_ban(actor, ban, reason):

    model = type(ban)

    require_admin(
        actor,
        f"moderation.change_{model._meta.model_name}",
    )

    if model is UserBan:
        target = User.objects.select_for_update().get(pk=ban.user_id)
        require_user_management(actor, target)
        recipients = [target]

    else:
        target = Team.objects.select_for_update().get(pk=ban.team_id)
        recipients = target.members.all()

    ban = model.objects.select_for_update().get(pk=ban.pk)

    if not ban.is_active:
        raise ValidationError("This ban is no longer active.")

    if isinstance(ban, TeamBan) and ban.disbanded:
        raise ValidationError("A disbanded team cannot be restored here.")

    ban.revoked_by = actor
    ban.revoked_at = timezone.now()
    ban.revoke_reason = validate_reason(reason)

    ban.save(update_fields=[
        "revoked_by",
        "revoked_at",
        "revoke_reason",
    ])

    record_audit(
        actor=actor,
        action="ban_revoked",
        target=target,
        description=f"{ban.reference}: {ban.revoke_reason}",
    )

    for recipient in recipients:
        send_moderation_notice(
            recipient,
            "Ban Revoked",
            f"Ban {ban.reference} has been removed.",
        )


@transaction.atomic
def issue_warning(actor, target, reason):

    require_admin(actor, "moderation.add_warning")

    reason = validate_reason(reason)

    if isinstance(target, User):
        require_user_management(actor, target)
        recipients = [target]
        fields = {"user": target}

    else:
        recipients = target.members.all()
        fields = {"team": target}

    warning = Warning.objects.create(
        issued_by=actor,
        reason=reason,
        **fields,
    )

    record_audit(
        actor=actor,
        action="warning_issued",
        target=target,
        description=reason,
    )

    for recipient in recipients:
        send_moderation_notice(
            recipient,
            "Official Warning",
            reason,
        )

    return warning


def ensure_team_allowed(team):
    if active_team_ban(team):
        raise ValidationError(
            f"This team is suspended. Contact {get_support_email()}."
        )


def ensure_players_allowed(player_ids):
    ids = tuple(player_ids)
    if User.objects.filter(pk__in=ids, groups__name__in=User.COMPETITION_STAFF).exists():
        raise ValidationError("Organizers and moderators cannot participate as players.")
    ensure_not_banned(ids)


def ensure_not_banned(player_ids):
    if UserBan.objects.active().filter(
        user_id__in=player_ids
    ).exists():
        raise ValidationError(
            "The selected lineup contains a banned player."
        )

def check_duration(actor, duration):
    if duration == "permanent" and not actor.has_perm("dashboard.permanent_ban"):
        raise PermissionDenied
    if get_dashboard_role(actor) == "moderator" and duration not in {"24h", "7d"}:
        raise PermissionDenied
