from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import connection, transaction
from django.db.models import F
from django.utils import timezone

from apps.moderation.services import (
    ensure_players_allowed,
    ensure_team_allowed,
)
from apps.notifications.services.events import notify_team

from .models import CareerEvent, Team, TeamMembership
from . import readiness


def active_entries(team):
    return team.registrations.filter(status__in=["pending", "accepted"],
                                     tournament__status__in=["open", "closed", "ongoing"])


def locked(team, player_id=None):
    entries = active_entries(team)
    if player_id is None:
        return entries.exists()
    return entries.filter(lineup__player_id=player_id).exists() or entries.filter(lineup__isnull=True).exists()


def check_space(team, player):
    ensure_team_allowed(team)
    ensure_players_allowed([team.captain_id, player.pk])

    if not team.game.is_active:
        raise ValidationError("This game is archived.")
    if team.members.filter(pk=player.pk).exists():
        raise ValidationError("This player is already on the roster.")
    if team.members.count() >= team.roster_limit:
        raise ValidationError("The roster is full.")


@transaction.atomic
def act(team_id, actor, action, data):
    if action not in {"save", "unsave", "cancel", "decline", "leave", "transfer", "remove"} and actor.competition_staff:
        raise PermissionDenied
    # Acquire the SQLite write lock before reading the last available seat.
    if connection.vendor == "sqlite" and action == "accept":
        Team.objects.filter(pk=team_id).update(is_recruiting=F("is_recruiting"))
    if action in {"start_check", "answer"}:
        return readiness.respond(team_id, actor, data)
    team = Team.objects.select_for_update().get(pk=team_id)
    if action not in {
        "save",
        "unsave",
        "leave",
        "decline",
        "cancel",
    }:
        ensure_team_allowed(team)

    captain = actor.pk == team.captain_id
    if action in {"invite", "remove", "transfer", "role", "recruit"} and not captain:
        raise PermissionDenied
    if action in {"save", "unsave"}:
        if action == "save":
            team.saved_by.add(actor)
            return "Team saved to favorites."
        team.saved_by.remove(actor)
        return "Removed from favorites."
    if action == "role":
        member = team.roster.filter(pk=data.get("id")).first()
        role = (
            team.game.roles.filter(
                pk=data.get("role"),
                is_active=True,
            ).first()
            if data.get("role")
            else None
        )
        if not member or (data.get("role") and not role):
            raise ValidationError("Choose a member and a valid role for this game.")
        if locked(team, member.user_id):
            raise ValidationError("This player is in a locked lineup.")
        member.role = role
        member.save(update_fields=["role"])
        team.activity.create(message=f"{member.user} now plays {role or 'Flex'}.")
        return "Role updated."
    if action == "recruit":
        team.is_recruiting = not team.is_recruiting
        team.save(update_fields=["is_recruiting"])
        message = "Recruitment enabled." if team.is_recruiting else "Recruitment paused."
        team.activity.create(message=message)
        return message
    if action in {"join", "invite"}:
        player = actor
        if action == "invite":
            player = get_user_model().objects.filter(username=data.get("username", "").strip(), is_active=True).first()
            if not player:
                raise ValidationError("Check the username and try again.")
        elif not team.is_recruiting:
            raise ValidationError("This team is not recruiting.")
        check_space(team, player)
        if team.requests.filter(user=player, status="pending").exists():
            raise ValidationError("There is already a pending request.")
        request_row = team.requests.create(user=player, kind=action)
        if action == "invite":
            notify_team(
                player,
                team,
                "New Team Invitation",
                f"{team.name} has invited you to join their roster.",
                topic="invite", action_kind="invite", reference=request_row.pk, priority="important",
            )
        else:
            notify_team(
                team.captain,
                team,
                "New Join Request",
                f"{player.username} has requested to join {team.name}.",
                topic="join", action_kind="join", reference=request_row.pk, priority="important", tab="?tab=recruit",
            )
        return "Invitation sent." if action == "invite" else "Join request sent."
    if action in {"accept", "decline", "cancel"}:
        entry = team.requests.select_for_update().filter(pk=data.get("id"), status="pending").first()
        if not entry:
            raise ValidationError("This request has already been handled.")
        sender, recipient = (team.captain_id, entry.user_id) if entry.kind == "invite" else (entry.user_id, team.captain_id)
        if actor.pk != (sender if action == "cancel" else recipient):
            raise PermissionDenied
        if action == "accept":
            check_space(team, entry.user)
            if not entry.user.is_active:
                raise ValidationError("Player unavailable.")
            TeamMembership.objects.create(team=team, user=entry.user)
            team.activity.create(message=f"{entry.user} joined the roster.")
            if team.members.count() >= team.roster_limit:
                team.requests.filter(status="pending").exclude(pk=entry.pk).update(
                    status="cancelled", responded_at=timezone.now())
                team.activity.create(message="Full squad reached.")
        entry.status = {"accept": "accepted", "decline": "rejected", "cancel": "cancelled"}[action]
        entry.responded_at = timezone.now()
        entry.save()
        if action in {"accept", "decline"}:
            recipient_user = (
                team.captain
                if entry.kind == "invite"
                else entry.user
            )
            status = entry.get_status_display().lower()
            request_type = (
                "invitation"
                if entry.kind == "invite"
                else "join request"
            )
            notify_team(
                recipient_user,
                team,
                f"Team Request {status.title()}",
                (
                    f"The {request_type} involving "
                    f"{entry.user.username} and {team.name} "
                    f"has been {status}."
                ),
                priority="success" if action == "accept" else "info", topic=entry.kind,
            )
        elif action == "cancel":
            recipient_user = (
                entry.user
                if entry.kind == "invite"
                else team.captain
            )
            notify_team(
                recipient_user,
                team,
                "Team Request Cancelled",
                f"A pending request involving {team.name} was cancelled.",
                topic=entry.kind,
            )
        return f"Request {entry.get_status_display().lower()}."
    if action in {"remove", "leave", "transfer"}:
        player_id = actor.pk if action == "leave" else data.get("id")
        if not player_id or locked(team, None if action == "transfer" else player_id):
            raise ValidationError("An active lineup protects this player or captaincy.")
        member = team.roster.filter(user_id=player_id).first()
        if not member or member.user_id == team.captain_id:
            raise ValidationError("Select another member or transfer leadership first.")
        if action == "transfer":
            ensure_players_allowed([member.user_id])

            if not member.user.is_active:
                raise ValidationError(
                    "The new captain must have an active account."
                )

            team.captain_id = member.user_id
            team.save(update_fields=["captain"])
            CareerEvent.objects.create(player=member.user, team=team, team_name=team.name, action="captain")
            team.activity.create(message=f"{member.user} became captain.")
            notify_team(
                member.user,
                team,
                "Team Leadership Transferred",
                f"You are now the captain of {team.name}.",
            )
            return "Leadership transferred."
        removed_user = member.user
        team.activity.create(
            message=f"{removed_user} left the roster.")
        member.delete()
        if action == "remove":
            notify_team(
                removed_user,
                team,
                "Team Membership Update",
                f"You have been removed from {team.name}.",
            )
        elif action == "leave":
            notify_team(
                team.captain,
                team,
                "Player Left Team",
                f"{removed_user.username} has left {team.name}.",
            )
        return "Roster updated."
    raise ValidationError("Unknown team action.")
