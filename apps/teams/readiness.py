"""Attendance belongs to one accepted registration and one schedule revision."""
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.moderation.services import (
    ensure_players_allowed,
    ensure_team_allowed,
)
from apps.tournaments.models import Tournament, TournamentRegistration
from apps.tournaments.services import eligibility
from .models import Attendance, Team, TeamReadiness


def available(event):
    return event.status in ("open", "closed") and event.start_date > timezone.now()


def matches(check, event):
    return check.current and (check.starts, check.ends) == (event.start_date, event.end_date)


@transaction.atomic
def respond(team_id, actor, data):
    # Same lock order as tournament registration.
    event = Tournament.objects.select_for_update().filter(pk=data.get("event")).first()
    team = Team.objects.select_for_update().get(pk=team_id)
    ensure_team_allowed(team)

    if event and event.is_suspended:
        raise ValidationError("This tournament is suspended.")

    entry = team.registrations.filter(tournament=event, status="accepted").first()
    if not entry or not available(event):
        raise ValidationError("This ready check is unavailable.")
    ensure_players_allowed(
        entry.lineup.values_list("player_id", flat=True)
    )

    check = entry.ready_checks.filter(current=True).first()
    if data.get("action") == "start_check":
        if actor.pk != team.captain_id:
            raise PermissionDenied
        if check and matches(check, event):
            raise ValidationError("A check is already open.")
        entry.ready_checks.filter(current=True).update(current=False)
        check = entry.ready_checks.create(starts=event.start_date, ends=event.end_date)
        Attendance.objects.bulk_create([Attendance(round=check, player_id=pk)
                                        for pk in entry.lineup.values_list("player_id", flat=True)])
        team.activity.create(private=True, message=f"Ready check opened for {event}.")
        return "Ready check sent to the roster."
    if not check or not matches(check, event) or str(check.pk) != data.get("round"):
        raise ValidationError("The schedule changed. Check the latest request.")
    answer = data.get("answer")
    if answer not in ("ready", "unavailable"):
        raise ValidationError("Choose your availability.")
    if not team.members.filter(pk=actor.pk).exists() or not check.answers.filter(player=actor).update(
            answer=answer, answered_at=timezone.now()):
        raise PermissionDenied
    return "Availability saved."


def attendance(entry, user):
    event = entry.tournament
    entry.can_check = entry.status == "accepted" and available(event)
    entry.past = []
    for check in entry.ready_checks.all():
        answers = list(check.answers.all())
        check.count = sum(a.answer == "ready" for a in answers)
        check.total = len(answers)
        check.mine = next((a for a in answers if a.player_id == user.pk), None)
        if matches(check, event) and entry.can_check:
            entry.active_check = check
        else:
            entry.past.append(check)


def opportunities(team):
    now = timezone.now()
    return team.game.tournaments.filter(status="open", registration_start__lte=now,
                                        registration_end__gt=now).exclude(
        pk__in=team.registrations.exclude(status="withdrawn").values("tournament_id")
    ).select_related("game", "game_mode").order_by("registration_end", "pk")


def assess(event, team):
    event.checks = eligibility(event, team)
    if team.supports(event) and team.capacity != event.capacity:
        event.checks = [(label, True if label == "Matching mode" else ok) for label, ok in event.checks]
    event.percent = round(100 * sum(ok for _, ok in event.checks) / len(event.checks))
    event.wait = [label for label, ok in event.checks if not ok] == ["Available slot"] and (
        event.registrations.filter(status="accepted").count() >= event.max_teams)
