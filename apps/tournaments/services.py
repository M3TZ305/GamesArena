from datetime import timedelta
from heapq import heapify, heappop, heappush

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.notifications.services.events import (
    notify_tournament,
    notify_tournament_participants,
)
from apps.teams.models import Team
from .models import Tournament


def clashes(event, team):
    end = event.end_date or event.start_date + timedelta(hours=2)
    return Tournament.objects.filter(
        registrations__team__members__in=team.members.all(),
        registrations__status__in=["accepted", "pending"],
        status__in=["open", "closed", "ongoing"], start_date__lt=end,
    ).exclude(pk=event.pk).filter(
        Q(end_date__gt=event.start_date) |
        Q(end_date=None, start_date__gt=event.start_date - timedelta(hours=2))
    ).distinct()


def offers(event, persist=False):
    """Compute FIFO seat reservations from release times, including elapsed offers."""
    now = timezone.now()
    queue = list(event.registrations.filter(status="waitlist").order_by("registered_at", "pk"))
    if not queue:
        return {}
    free = max(0, event.max_teams - event.registrations.filter(status="accepted").count())
    available = [now] * free
    heapify(available)
    result = {}
    deadline = event.start_date
    for entry in sorted(queue, key=lambda e: e.offer_until is None):
        if not available:
            break
        start = max(heappop(available), entry.registered_at)
        until = entry.offer_until or min(start + timedelta(minutes=15), deadline)
        if until <= now:
            heappush(available, until)
            if persist:
                entry.status = "withdrawn"
                entry.save(update_fields=["status"])
            result[entry.team_id] = None
        else:
            result[entry.team_id] = until
            if persist and not entry.offer_until:
                entry.offer_until = until
                entry.save(update_fields=["offer_until"])
    return result


def checklist(event):
    entries = event.registrations
    accepted = entries.filter(status="accepted")
    full = accepted.count() == event.max_teams
    return [
        ("Event details complete", bool(event.title and event.rules and event.game.is_active)),
        ("Registration closed", event.status == "closed"),
        ("All entries reviewed", not entries.filter(status="pending").exists()),
        ("Bracket filled", full),
        ("Attendance confirmed", not event.check_in_start or
         (full and not accepted.filter(checked_in_at=None).exists())),
        ("Rosters ready", full and all(t.capacity == t.members.count() == event.capacity for t in participants(event))),
    ]


def eligibility(event, team, *, reviewing=False):
    entries = event.registrations
    overlapping = entries.filter(status__in=["accepted", "pending", "waitlist"], team__members__in=team.members.all())
    checks = [
        ("No schedule conflict", not clashes(event, team).exists()),
        ("Same game", team.game_id == event.game_id),
        ("Matching mode", team.capacity == event.capacity),
        ("Complete roster", team.members.count() == event.capacity),
        ("Available slot", entries.filter(status="accepted").count() +
         sum(bool(until) for until in offers(event).values()) < event.max_teams),
        ("No player on another entry", not overlapping.exclude(team=team).exists()),
    ]
    if not reviewing:
        checks += [
            ("Registration open", event.accepting),
            ("No existing entry", not entries.filter(team=team).exclude(status="withdrawn").exists()),
        ]
    return checks


def validate_team(event, team, reviewing=False, reserved=False):
    failures = [label for label, ok in eligibility(event, team, reviewing=reviewing) if not ok and not (reserved and label == "Available slot")]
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
    if action in {"save", "unsave"}:
        if action == "save":
            event.bookmarks.get_or_create(user=user)
            return "Tournament saved."
        event.bookmarks.filter(user=user).delete()
        return "Removed from saved tournaments."
    if action in {"register", "withdraw", "waitlist", "claim", "checkin", "recruit", "stop_recruiting"}:
        team = Team.objects.select_for_update().filter(pk=data.get("team"), captain=user).first()
        if not team or event.status not in {"open", "closed"}:
            raise PermissionDenied
        active_offers = offers(event, persist=True)
        if action in {"recruit", "stop_recruiting"}:
            if action == "stop_recruiting":
                event.recruiting.remove(team)
                return "Recruitment removed."
            if not (event.accepting and team.game_id == event.game_id and team.is_recruiting
                    and team.capacity == event.capacity and team.members.count() < event.capacity):
                raise ValidationError("Choose a recruiting team with an open position.")
            event.recruiting.add(team)
            return "Your team is listed for this tournament."
        if action == "checkin":
            if not event.checking_in or not event.registrations.filter(
                team=team, status="accepted", checked_in_at=None
            ).update(checked_in_at=timezone.now()):
                raise ValidationError("Check-in is unavailable.")
            return "Attendance confirmed."
        if action == "claim":
            if not active_offers.get(team.pk) or event.registrations.filter(status="accepted").count() >= event.max_teams:
                raise ValidationError("This seat is no longer reserved for your team.")
            validate_team(event, team, reviewing=True, reserved=True)
            entry = event.registrations.get(team=team, status="waitlist")
            entry.status = "accepted"
            entry.reviewed_at = timezone.now()
            if event.check_in_start and timezone.now() >= event.check_in_start:
                entry.checked_in_at = timezone.now()
            entry.offer_until = None
            entry.save()
            return "Seat confirmed."
        if action == "waitlist":
            if event.registrations.filter(status="accepted").count() < event.max_teams:
                raise ValidationError("The waiting list opens when the bracket is full.")
            validate_team(event, team, reserved=True)
            event.registrations.update_or_create(team=team, defaults={
                "status": "waitlist", "registered_at": timezone.now(), "offer_until": None,
                "checked_in_at": None, "reviewed_at": None, "rejection_reason": "",
            })
            return "Added to the waiting list."
        if action == "register":
            validate_team(event, team)
            event.registrations.update_or_create(team=team, defaults={
                "status": "pending", "checked_in_at": None, "offer_until": None, "registered_at": timezone.now(), "reviewed_at": None, "rejection_reason": "",
            })
            notify_tournament(
                event.organizer,
                event,
                "New Tournament Registration",
                (
                    f"{team.name} has submitted a registration "
                    f"for {event.title}."
                ),
                email=False,
            )
            return "Entry submitted for review."
        if not event.registrations.filter(team=team, status__in=["pending", "accepted", "waitlist"]).update(status="withdrawn"):
            raise ValidationError("No active entry to withdraw.")
        offers(event, persist=True)
        return "Entry withdrawn."

    if event.organizer_id != user.pk or not user.has_perm("tournaments.add_tournament"):
        raise PermissionDenied
    if action == "announce":
        body = data.get("body", "").strip()
        if not 1 <= len(body) <= 1500:
            raise ValidationError("Write an announcement of up to 1,500 characters.")
        event.announcements.create(body=body, pinned=bool(data.get("pinned")))
        notify_tournament_participants(
            event,
            "New Tournament Announcement",
            (
                f"A new announcement has been posted "
                f"for {event.title}."
            ),
            email=False,
            exclude_user_id=user.pk,
        )
        return "Announcement posted."
    if action in {"pin", "delete_post", "edit_post"}:
        post = event.announcements.filter(pk=data.get("post")).first()
        if not post:
            raise ValidationError("Announcement unavailable.")
        if action == "delete_post":
            post.delete()
            return "Announcement removed."
        if action == "pin":
            post.pinned = not post.pinned
        else:
            post.body = data.get("body", "").strip()
            if not 1 <= len(post.body) <= 1500:
                raise ValidationError("Check the announcement length.")
        post.save()
        return "Announcement updated."
    if action == "release":
        if not (event.status in {"open", "closed"} and event.check_in_end
                and event.check_in_end <= timezone.now() < event.start_date):
            raise ValidationError("Release a no-show after check-in and before the start.")
        if not event.registrations.filter(pk=data.get("entry"), status="accepted", checked_in_at=None).update(
            status="withdrawn", rejection_reason="Missed check-in"
        ):
            raise ValidationError("No eligible entry.")
        offers(event, persist=True)
        return "Seat released to the waiting list."
    if action in {"accept", "reject"}:
        entry = event.registrations.filter(pk=data.get("entry"), status="pending").first()
        if not entry or event.status not in {"open", "closed"}:
            raise ValidationError("This entry is no longer available.")
        if action == "accept":
            if event.check_in_end and timezone.now() >= event.check_in_end:
                raise ValidationError("Check-in has closed.")
            team = Team.objects.select_for_update().get(pk=entry.team_id)
            validate_team(event, team, reviewing=True)
            entry.status = "accepted"
        else:
            entry.status = "rejected"
            entry.rejection_reason = data.get("reason", "").strip()[:200]
        entry.reviewed_at = timezone.now()
        entry.save()
        if entry.status == "accepted":
            notify_tournament(
                entry.team.captain,
                event,
                "Tournament Registration Accepted",
                (
                    f"Your team {entry.team.name} has been "
                    f"accepted into {event.title}."
                ),
            )
        else:
            message = (
                f"Your team's registration for "
                f"{event.title} was declined."
            )
            if entry.rejection_reason:
                message += f"\nReason: {entry.rejection_reason}"
            notify_tournament(
                entry.team.captain,
                event,
                "Tournament Registration Declined",
                message,
            )
        return f"Entry {entry.get_status_display().lower()}."

    allowed = {"draft": ["open"], "open": ["closed", "cancelled"],
               "closed": ["open", "ongoing", "cancelled"], "ongoing": ["cancelled"]}
    if action not in allowed.get(event.status, []):
        raise ValidationError("This transition is unavailable.")
    if action == "open" and (event.registration_end <= timezone.now() or not event.game.is_active):
        raise ValidationError("Check the game availability and registration deadline.")
    if action == "ongoing":
        incomplete = [label for label, ok in checklist(event) if not ok]
        if incomplete:
            raise ValidationError("Not ready: " + ", ".join(incomplete))
        event.registrations.filter(status="waitlist").update(status="withdrawn")
    event.status = action
    event.save(update_fields=["status"])
    if action == "cancelled":
        notify_tournament_participants(
            event,
            "Tournament Cancelled",
            f"{event.title} has been cancelled by the organizer.",
            statuses=("accepted", "pending", "waitlist"),
            email=True,
            exclude_user_id=user.pk,
        )
    elif action == "ongoing":
        notify_tournament_participants(
            event,
            "Tournament Started",
            f"{event.title} has officially started.",
            email=False,
            exclude_user_id=user.pk,
        )
    return f"Tournament status: {event.phase}."
