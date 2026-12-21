from django.core.exceptions import PermissionDenied, ValidationError
from django.db.models import Q
from django.db import transaction
from django.utils import timezone

from apps.accounts.auth_forms import GameArenaPasswordResetForm
from apps.accounts.models import (
    EmailVerification,
    PermissionOverride,
    User,
)
from apps.accounts.services import revoke_organizer_role
from apps.moderation.services import (
    active_user_ban,
    active_team_ban,
    ban_user,
    ban_team,
    revoke_ban,
    issue_warning,
    force_logout,
    ensure_team_allowed,
    ensure_not_banned,
    ensure_players_allowed,
    send_moderation_notice,
)
from apps.notifications.services.email import send_event_email
from apps.notifications.services.events import (
    dispatch_notification,
    notify_tournament_participants,
)
from apps.teams.models import CareerEvent
from apps.teams.services import locked
from apps.tournaments.competition import advance
from apps.tournaments.services import offers

from ..permissions import require_user_management
from .audit import record_audit


def audit(actor, action, target, reason=""):
    record_audit(
        actor=actor,
        action=action,
        target=target,
        description=reason[:1000],
    )


def require_superuser(actor):
    if not actor.is_superuser:
        raise PermissionDenied


def require_verified(user):
    if not EmailVerification.objects.filter(
        user=user,
        email=user.email,
        verified_at__isnull=False,
    ).exists():
        raise ValidationError(
            "This account must complete email verification."
        )


def snapshot(section, item, action):
    # Keep credentials, personal fields, message bodies and uploaded files out of audit logs.
    if not item:
        return {}
    keys = {
        "users": ["is_active"], "teams": ["captain_id", "is_recruiting"],
        "tournaments": ["status", "is_suspended", "organizer_id", "featured"],
        "settings": ["maintenance_mode", "registration_enabled", "organizer_applications_enabled",
                     "team_creation_enabled", "tournament_creation_enabled", "tournament_registration_enabled",
                     "permanent_bans_enabled", "custom_bans_enabled", "default_ban_days"],
    }
    result = {key: getattr(item, key) for key in keys.get(section, [])}
    if section == "users" and action in {"groups", "revoke_organizer"}:
        result["roles"] = sorted(item.groups.values_list("name", flat=True))
    if section == "users" and action == "permissions":
        result.update(dict(item.permission_overrides.values_list("permission__codename", "effect")))
    if section == "groups":
        result["permissions"] = set(item.permissions.values_list("codename", flat=True))
    return result


def change_note(form, section, item, action):
    before = getattr(form, "audit_before", {})
    after = snapshot(section, item, action)
    notes = []
    for key in sorted(set(before) | set(after)):
        old, new = before.get(key, "inherit"), after.get(key, "inherit")
        if old == new:
            continue
        if isinstance(old, set) and isinstance(new, set):
            notes.append(f"Added {sorted(new-old)}, removed {sorted(old-new)}")
        else:
            notes.append(f"{key}: {old} → {new}")
    if action == "remove":
        notes.append(f"Removed user #{form.cleaned_data['member'].pk}")
    if not notes and action == "edit":
        notes.append("Fields changed: " + ", ".join(form.changed_data))
    return " · ".join(filter(None, [form.cleaned_data.get("reason"), *notes]))


def user_action(request, action, user, form):

    actor = request.user
    data = form.cleaned_data

    if action == "add":
        user = form.save()

        EmailVerification.objects.create(
            user=user,
            email=user.email,
        )

        audit(actor, "user_created", user)
        return

    require_user_management(actor, user)

    if user.is_superuser and action in {
        "deactivate", "ban", "groups", "permissions"
    }:
        raise PermissionDenied

    reason = data.get("reason", "")

    if action == "edit":
        form.save()

    elif action == "activate":
        require_verified(user)
        user.is_active = True
        user.save(update_fields=["is_active"])

    elif action == "deactivate":
        user.is_active = False
        user.save(update_fields=["is_active"])
        force_logout(user)

    elif action == "logout":
        force_logout(user)

    elif action == "reset":

        if not user.is_active:
            raise ValidationError(
                "Password reset requires an active account."
            )

        require_verified(user)

        reset = GameArenaPasswordResetForm(
            {"email": user.email}
        )

        if not reset.is_valid():
            raise ValidationError("Invalid account email.")

        transaction.on_commit(
            lambda: reset.save(
                request=request,
                use_https=request.is_secure(),
                email_template_name=(
                    "notifications/emails/password_reset.txt"
                ),
                html_email_template_name=(
                    "notifications/emails/password_reset.html"
                ),
                subject_template_name=(
                    "notifications/emails/password_subject.txt"
                ),
            )
        )

    elif action == "groups":
        require_superuser(actor)
        form.save()

    elif action == "permissions":
        require_superuser(actor)

        permission = data["permission"]

        if data["effect"] == "inherit":
            PermissionOverride.objects.filter(
                user=user,
                permission=permission,
            ).delete()

        else:
            PermissionOverride.objects.update_or_create(
                user=user,
                permission=permission,
                defaults={"effect": data["effect"]},
            )

    elif action == "revoke_organizer":
        revoke_organizer_role(user, actor)

    elif action == "ban":

        ban_user(
            actor,
            user,
            reason,
            data["duration"],
            data.get("expires_at"),
        )

        return

    elif action == "unban":
        ban = active_user_ban(user)

        if not ban:
            raise ValidationError("No active ban.")

        revoke_ban(actor, ban, reason)
        return

    elif action == "warn":
        issue_warning(actor, user, reason)
        return

    else:
        raise ValidationError("Unknown account action.")

    audit(actor, f"user_{action}", user, change_note(form, "users", user, action))


def team_action(actor, action, team, form):

    data = form.cleaned_data
    reason = data.get("reason", "")

    if action == "ban":

        ban_team(
            actor,
            team,
            reason,
            data["duration"],
            data.get("expires_at"),
        )

        return

    if action == "disband":

        if locked(team):
            raise ValidationError(
                "Resolve active tournament entries first."
            )

        ban_team(
            actor,
            team,
            reason,
            "permanent",
            disbanded=True,
        )

        return

    if action == "unban":
        ban = active_team_ban(team)

        if not ban:
            raise ValidationError("No active team ban.")

        revoke_ban(actor, ban, reason)
        return

    if action == "warn":
        issue_warning(actor, team, reason)
        return

    if action == "edit":

        if data["is_recruiting"]:
            ensure_team_allowed(team)

        form.save()

    elif action == "pause_recruitment":

        team.is_recruiting = False

        team.save(update_fields=["is_recruiting"])

    elif action in {"transfer", "remove"}:

        member = data["member"]

        if member.pk == team.captain_id:
            raise ValidationError("Select another member.")

        membership = team.roster.select_for_update().filter(
            user=member
        ).first()

        if not membership:
            raise ValidationError("Membership no longer exists.")

        if locked(
            team,
            None if action == "transfer" else member.pk,
        ):
            raise ValidationError(
                "An active competition protects this roster."
            )

        if action == "transfer":

            if not member.is_active:
                raise ValidationError(
                    "The new captain must have an active account."
                )

            ensure_players_allowed([member.pk])

            team.captain = member
            team.save(update_fields=["captain"])

            CareerEvent.objects.create(
                player=member,
                team=team,
                team_name=team.name,
                action="captain",
            )

            notice = f"You are now the captain of {team.name}."

        else:
            membership.delete()

            notice = (
                f"Your membership in {team.name} "
                "has been removed by an administrator."
            )

        team.activity.create(message=notice)

        send_moderation_notice(
            member,
            "Team Management Update",
            notice,
        )

    else:
        raise ValidationError("Unknown team action.")

    audit(actor, f"team_{action}", team, change_note(form, "teams", team, action))


def tournament_action(actor, action, event, form):

    data = form.cleaned_data
    reason = data.get("reason", "")

    if action == "edit":

        if event.status in {"completed", "cancelled"}:
            raise ValidationError(
                "Finalized tournaments cannot be edited."
            )

        form.save()

    elif action in {"suspend", "resume"}:

        if event.status in {"completed", "cancelled"}:
            raise ValidationError(
                "This competition has already ended."
            )

        event.is_suspended = action == "suspend"

        event.save(update_fields=["is_suspended"])

    elif action == "cancel":

        if event.status in {"completed", "cancelled"}:
            raise ValidationError(
                "This tournament cannot be cancelled."
            )

        event.status = "cancelled"
        event.is_suspended = False

        event.save(update_fields=[
            "status",
            "is_suspended",
        ])

    elif action == "transfer":

        if event.status in {"completed", "cancelled"}:
            raise ValidationError("Tournament already ended.")

        organizer = data["organizer"]

        ensure_not_banned([organizer.pk])
        if event.registrations.filter(status__in=["pending", "accepted", "waitlist"]).filter(
            Q(team__captain=organizer) | Q(lineup__player=organizer)
        ).exists():
            raise ValidationError("A participant cannot organize this tournament.")

        if not organizer.has_perm("tournaments.add_tournament"):
            raise ValidationError(
                "The selected organizer lacks tournament permission."
            )

        event.organizer = organizer

        event.save(update_fields=["organizer"])

    else:
        raise ValidationError("Unknown tournament action.")

    audit(actor, f"tournament_{action}", event, change_note(form, "tournaments", event, action))

    if action != "edit":

        notify_tournament_participants(
            event,
            "Tournament Management Update",
            f"{event.title}: {action.title()}.\n{reason}",
            statuses=("accepted", "pending", "waitlist"),
            email=True,
        )


def disqualify_entry(actor, entry, reason):

    event = type(entry.tournament).objects.select_for_update().get(
        pk=entry.tournament_id
    )

    if event.status not in {"draft", "open", "closed"}:
        raise ValidationError(
            "The bracket has started. Suspend the tournament "
            "and review its competition state."
        )

    if event.contests.exists():
        raise ValidationError("An existing bracket protects this entry.")

    if entry.status not in {
        "accepted", "pending", "waitlist"
    }:
        raise ValidationError("This entry is not active.")

    entry.status = "rejected"
    entry.rejection_reason = reason[:200]
    entry.reviewed_at = timezone.now()
    entry.offer_until = None

    entry.save()

    offers(event, persist=True)

    audit(actor, "team_disqualified", entry, reason)

    send_moderation_notice(
        entry.team.captain,
        "Tournament Disqualification",
        f"{event.title}\n{reason}",
    )


def resolve_match(actor, contest, data):

    event = type(contest.tournament).objects.select_for_update().get(
        pk=contest.tournament_id
    )

    if (
        event.status != "ongoing"
        or event.is_suspended
        or contest.reviewer_id
        or not contest.reporter_id
        or not contest.dispute
    ):
        raise ValidationError(
            "Only unresolved disputed results can be corrected."
        )

    for entry in (contest.left, contest.right):

        ensure_team_allowed(entry.team)

        ensure_not_banned(
            entry.lineup.values_list("player_id", flat=True)
        )

    from apps.tournaments.rules import validate_score
    validate_score(event, contest.stage, data["left_score"], data["right_score"])
    old_score = (contest.left_score, contest.right_score)
    contest.left_score = data["left_score"]
    contest.right_score = data["right_score"]
    contest.reviewer = actor

    contest.save()

    advance(event, contest.stage)

    audit(
        actor,
        "match_dispute_resolved",
        contest,
        f"{old_score} → {(contest.left_score, contest.right_score)} · " + data["reason"],
    )


def send_announcement(actor, data):

    audience = data["audience"]

    users = User.objects.filter(is_active=True)

    if audience == "user":
        users = users.filter(pk=data["recipient"].pk)

    elif audience == "players":
        users = users.filter(groups__name="Player")

    elif audience == "organizers":
        users = users.filter(groups__name="Organizers")

    elif audience == "team":
        users = users.filter(teams=data["team"])

    users = users.distinct()

    title = data["title"]
    message = data["message"]
    delivery = data["delivery"]

    count = 0

    for user in users.iterator():

        dispatch_notification(
            recipient=user,
            title=title,
            message=message,
            in_app=delivery in {"in_app", "both"},
            email_sender=(
                send_event_email
                if delivery in {"email", "both"}
                else None
            ),
            email_args=(user, title, message),
        )

        count += 1

    audit(
        actor,
        "announcement_sent",
        None,
        f"{title}; audience={audience}; recipients={count}",
    )