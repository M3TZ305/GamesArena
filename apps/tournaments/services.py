from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.teams.models import Team
from .models import Tournament


def eligibility(event, team, *, reviewing=False):
    entries = event.registrations
    overlapping = entries.filter(status__in=["accepted", "pending"], team__members__in=team.members.all())
    checks = [
        ("Same game", team.game_id == event.game_id),
        ("Complete roster", team.members.count() == event.game.team_size),
        ("Available slot", entries.filter(status="accepted").count() < event.max_teams),
        ("No player on another entry", not overlapping.exclude(team=team).exists()),
    ]
    if not reviewing:
        checks += [
            ("Registration open", event.accepting),
            ("No existing entry", not entries.filter(team=team).exclude(status="withdrawn").exists()),
        ]
    return checks


def validate_team(event, team, reviewing=False):
    failures = [label for label, ok in eligibility(event, team, reviewing=reviewing) if not ok]
    if failures:
        raise ValidationError("Check your entry: " + ", ".join(failures))


def participants(event):
    """Accepted teams for the matches app, in registration order."""
    return Team.objects.filter(registrations__tournament=event, registrations__status="accepted").order_by(
        "registrations__registered_at", "pk"
    )


@transaction.atomic
def act(event_id, user, data):
    event = Tournament.objects.select_for_update().get(pk=event_id)
    action = data.get("action")
    if action in {"register", "withdraw"}:
        team = Team.objects.select_for_update().filter(pk=data.get("team"), captain=user).first()
        if not team or event.status not in {"open", "closed"}:
            raise PermissionDenied
        if action == "register":
            validate_team(event, team)
            event.registrations.update_or_create(team=team, defaults={
                "status": "pending", "registered_at": timezone.now(), "reviewed_at": None, "rejection_reason": "",
            })
            return "Entry submitted for review."
        if not event.registrations.filter(team=team, status__in=["pending", "accepted"]).update(status="withdrawn"):
            raise ValidationError("No active entry to withdraw.")
        return "Entry withdrawn."

    if event.organizer_id != user.pk:
        raise PermissionDenied
    if action in {"accept", "reject"}:
        entry = event.registrations.filter(pk=data.get("entry"), status="pending").first()
        if not entry or event.status not in {"open", "closed"}:
            raise ValidationError("This entry is no longer available.")
        if action == "accept":
            team = Team.objects.select_for_update().get(pk=entry.team_id)
            validate_team(event, team, reviewing=True)
            entry.status = "accepted"
        else:
            entry.status = "rejected"
            entry.rejection_reason = data.get("reason", "").strip()[:200]
        entry.reviewed_at = timezone.now()
        entry.save()
        return f"Entry {entry.get_status_display().lower()}."

    allowed = {"draft": ["open"], "open": ["closed", "cancelled"],
               "closed": ["open", "ongoing", "cancelled"], "ongoing": ["cancelled"]}
    if action not in allowed.get(event.status, []):
        raise ValidationError("This transition is unavailable.")
    if action == "open" and (event.registration_end <= timezone.now() or not event.game.is_active):
        raise ValidationError("Check the game availability and registration deadline.")
    if action == "ongoing":
        if event.registrations.filter(status="pending").exists():
            raise ValidationError("Review all pending entries before starting.")
        teams = list(participants(event))
        if len(teams) != event.max_teams:
            raise ValidationError("Fill all bracket slots before starting.")
        if any(t.members.count() != event.game.team_size for t in teams):
            raise ValidationError("Every team must have a full roster.")
    event.status = action
    event.save(update_fields=["status"])
    return f"Tournament status: {event.phase}."
