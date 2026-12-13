from django.contrib.auth import get_user_model
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Team, TeamMembership


def locked(team):
    return team.registrations.filter(status__in=["pending", "accepted"],
                                     tournament__status__in=["open", "closed", "ongoing"]).exists()


def check_space(team, player):
    if locked(team):
        raise ValidationError("Withdraw from active events before changing the roster.")
    if team.members.filter(pk=player.pk).exists():
        raise ValidationError("This player is already on the roster.")
    if team.members.count() >= team.game.team_size:
        raise ValidationError("The roster is full.")


@transaction.atomic
def act(team_id, actor, action, data):
    team = Team.objects.select_for_update().select_related("game").get(pk=team_id)
    captain = actor.pk == team.captain_id
    if action in {"invite", "remove", "transfer"} and not captain:
        raise PermissionDenied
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
        team.requests.create(user=player, kind=action)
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
            TeamMembership.objects.create(team=team, user=entry.user)
        entry.status = {"accept": "accepted", "decline": "rejected", "cancel": "cancelled"}[action]
        entry.responded_at = timezone.now()
        entry.save()
        return f"Request {entry.get_status_display().lower()}."
    if action in {"remove", "leave", "transfer"}:
        if locked(team):
            raise ValidationError("The roster is locked for a competition.")
        player_id = actor.pk if action == "leave" else data.get("id")
        member = team.roster.filter(user_id=player_id).first()
        if not member or member.user_id == team.captain_id:
            raise ValidationError("Select another member or transfer leadership first.")
        if action == "transfer":
            team.captain_id = member.user_id
            team.save(update_fields=["captain"])
            return "Leadership transferred."
        member.delete()
        return "Roster updated."
    raise ValidationError("Unknown team action.")
