from datetime import timedelta
from heapq import heapify, heappop, heappush

from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.dashboard.services.platform import get_platform_settings
from apps.moderation.services import (
    ensure_players_allowed,
    ensure_team_allowed,
)
from apps.notifications.services.events import (
    notify_tournament,
    notify_tournament_participants,
)
from apps.teams.models import Team
from .models import Tournament


def clashes(event, team, players=None):
    end = event.end_date or event.start_date + timedelta(hours=2)
    return Tournament.objects.filter(
        registrations__lineup__player_id__in=players if players is not None else team.members.values("pk"),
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
                notify_tournament(entry.team.captain, event, "A seat is available", f"Claim your place in {event} before the offer expires.",
                    priority="critical", topic="reminder", action_kind="claim", reference=entry.pk,
                    anchor="#entry", expires_at=until)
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
        ("Rosters ready", full and all(e.lineup.count() == event.capacity for e in accepted.prefetch_related("lineup"))),
    ]


def candidates(event, team):
    return team.roster.select_related("user__profile", "role").order_by("-user__is_active", "pk")


def select_players(event, team, data):
    rows = list(candidates(event, team))
    ids = data.getlist("players") if hasattr(data, "getlist") else data.get("players", [])
    if not ids and len(rows) == event.capacity:
        ids = [m.user_id for m in rows]
    chosen = set(map(str, ids))
    selected = [m for m in rows if str(m.user_id) in chosen and m.user.is_active]
    if len(selected) != event.capacity or len(ids) != event.capacity:
        raise ValidationError(f"Select exactly {event.capacity} active members.")
    return selected


def eligibility(event, team, *, reviewing=False, players=None):
    entries = event.registrations
    explicit = players is not None
    if players is None:
        players = list(team.members.values_list("pk", flat=True))
    overlapping = entries.filter(status__in=["accepted", "pending", "waitlist"], lineup__player_id__in=players)
    checks = [
        ("No schedule conflict", not clashes(event, team, players).exists()),
        ("Same game", team.game_id == event.game_id),
        ("Matching mode", team.supports(event) if explicit else team.capacity == event.capacity),
        ("Complete roster", len(players) >= event.capacity),
        ("Available slot", entries.filter(status="accepted").count() +
         sum(bool(until) for until in offers(event).values()) < event.max_teams),
        ("No player on another entry", not overlapping.exclude(team=team).exists()),
        ("One team per captain", not entries.filter(team__captain_id=team.captain_id,
            status__in=["accepted", "pending", "waitlist"]).exclude(team=team).exists()),
    ]
    if not reviewing:
        checks += [
            ("Registration open", event.accepting),
            ("No existing entry", not entries.filter(team=team).exclude(status="withdrawn").exists()),
        ]
    return checks


ENTRY_ERRORS = {
    "No schedule conflict": "A selected player has a scheduling conflict with another tournament.",
    "Same game": "Choose a team for this game.",
    "Matching mode": "Choose a team that supports this tournament mode.",
    "Complete roster": "Complete your roster before registering.",
    "Available slot": "No places are available. Check the waiting list.",
    "No player on another entry": "A selected player is already registered with another team.",
    "One team per captain": "You already have a team in this tournament.",
    "Registration open": "Registration is closed.",
    "No existing entry": "Your team is already registered.",
}


def validate_team(event, team, reviewing=False, reserved=False, selection=None):
    if reviewing:
        players = list(event.registrations.get(team=team).lineup.values_list("player_id", flat=True))
        if len(players) != event.capacity or team.members.filter(pk__in=players, is_active=True).count() != event.capacity:
            raise ValidationError("Lineup changed. Withdraw and submit a new entry.")
    else:
        players = [m.user_id for m in selection]
    ensure_team_allowed(team)
    if event.organizer_id == team.captain_id or event.organizer_id in players:
        raise ValidationError("The organizer cannot participate in their own tournament.")
    ensure_players_allowed([team.captain_id, *players])
    for label, ok in eligibility(event, team, reviewing=reviewing, players=players):
        if not ok and not (reserved and label == "Available slot"):
            raise ValidationError(ENTRY_ERRORS[label])


def participants(event):
    """Accepted teams for the matches app, in registration order."""
    return Team.objects.filter(registrations__tournament=event, registrations__status="accepted").order_by(
        "registrations__registered_at", "pk"
    )


def submit(event, team, selection, values):
    entry = event.registrations.filter(team=team).first() or event.registrations.model(tournament=event, team=team)
    for key, value in values.items():
        setattr(entry, key, value)
    entry.selection = selection
    entry.save()


@transaction.atomic
def act(event_id, user, data, files=None):
    event = Tournament.objects.select_for_update().get(pk=event_id)
    action = data.get("action")
    if event.is_suspended and action not in {
        "save",
        "unsave",
        "withdraw",
        "stop_recruiting",
    }:
        raise ValidationError(
            "This tournament has been suspended."
        )

    if action in {"register", "waitlist", "claim"}:
        if not get_platform_settings().tournament_registration_enabled:
            raise ValidationError(
                "Tournament registration is currently disabled."
            )

    if action in {"report", "confirm", "dispute", "resolve"}:
        from .competition import decide
        return decide(event, user, data, files or {})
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
        if action not in {"withdraw", "stop_recruiting"}:
            if user.competition_staff or event.organizer_id == user.pk:
                raise PermissionDenied
            ensure_team_allowed(team)

        if action == "checkin":
            entry = event.registrations.filter(
                team=team,
                status="accepted",
            ).first()
            if not entry:
                raise ValidationError("No accepted registration.")
            ensure_players_allowed(
                entry.lineup.values_list(
                    "player_id",
                    flat=True,
                )
            )

        active_offers = offers(event, persist=True)
        if action in {"recruit", "stop_recruiting"}:
            if action == "stop_recruiting":
                event.recruiting.remove(team)
                return "Recruitment removed."
            if not (event.accepting and team.game_id == event.game_id and team.is_recruiting
                    and team.supports(event) and team.members.count() < event.capacity):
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
        if action in {"register", "waitlist"}:
            selection = select_players(event, team, data)
        if action == "waitlist":
            if event.registrations.filter(status="accepted").count() < event.max_teams:
                raise ValidationError("The waiting list opens when the bracket is full.")
            validate_team(event, team, reserved=True, selection=selection)
            submit(event, team, selection, {
                "status": "waitlist", "registered_at": timezone.now(), "offer_until": None,
                "checked_in_at": None, "reviewed_at": None, "rejection_reason": "",
            })
            return "Added to the waiting list."
        if action == "register":
            validate_team(event, team, selection=selection)
            submit(event, team, selection, {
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
            if entry.team.captain_id == user.pk or entry.lineup.filter(player=user).exists():
                raise PermissionDenied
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
        from .competition import start
        start(event)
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
