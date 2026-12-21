from collections import OrderedDict
from datetime import timedelta

from django.core.exceptions import ValidationError
from django.db.models import Q
from django.utils import timezone

from apps.teams.models import Friendly, TeamRequest
from apps.tournaments.models import Contest, TournamentRegistration


def actionable(user):
    now = timezone.now()
    pending = TeamRequest.objects.filter(status="pending")
    entries = TournamentRegistration.objects.filter(team__captain=user, tournament__status__in=["open", "closed"])
    games = Contest.objects.filter(tournament__status="ongoing", reviewer=None, reporter__isnull=False)
    choices = {
        "invite": pending.filter(user=user, kind="invite"),
        "join": pending.filter(team__captain=user, kind="join"),
        "friendly": Friendly.objects.filter(guest__captain=user, status="pending", starts__gt=now),
        "score": games.filter(Q(left__team__captain=user) | Q(right__team__captain=user), dispute="").exclude(reporter=user),
        "checkin": entries.filter(status="accepted", checked_in_at=None, tournament__check_in_start__lte=now,
                                   tournament__check_in_end__gt=now),
        "claim": entries.filter(status="waitlist", offer_until__gt=now),
    }
    if user.has_perm("tournaments.add_tournament"):
        choices["resolve"] = games.filter(tournament__organizer=user).exclude(dispute="")
    valid = Q(pk__in=[])
    for kind, rows in choices.items():
        valid |= Q(action_kind=kind, reference__in=rows.order_by().values("pk"))
    return valid & Q(handled=False) & (Q(expires_at=None) | Q(expires_at__gt=now))


def prepare(rows, user):
    rows = list(rows)
    ids = [n.pk for n in rows if n.action_kind]
    active = set(user.notifications.filter(actionable(user), pk__in=ids).values_list("pk", flat=True)) if ids else set()
    requests = TeamRequest.objects.select_related("team", "user__profile", "user__player_card").in_bulk(
        [n.reference for n in rows if n.action_kind in ("invite","join") and n.pk in active])
    challenges = Friendly.objects.select_related("guest").in_bulk(
        [n.reference for n in rows if n.action_kind == "friendly" and n.pk in active])
    now = timezone.now()
    today = timezone.localdate()
    for n in rows:
        n.expired = bool(n.expires_at and n.expires_at <= now)
        n.active = n.pk in active
        n.fresh = n.created_at > now - timedelta(minutes=1)
        age = (today - timezone.localdate(n.created_at)).days
        n.section = ("Action required" if n.active else "Today" if age == 0 else "Yesterday" if age == 1
                     else "This week" if age <= today.weekday() else "Earlier")
        n.icon = {"team":"people", "tournament":"trophy", "match":"controller",
                  "organizer":"shield-check", "account":"person"}.get(n.category, "bell")
        if n.action_kind.startswith("notice_"):
            n.icon = {"general": "megaphone", "tournament": "trophy", "reminder": "alarm",
                      "important": "exclamation-triangle", "maintenance": "tools", "game": "controller",
                      "recruitment": "people"}.get(n.action_kind[7:], "bell")
        if n.priority == "achievement":
            n.icon = "award-fill"
        if n.active and n.action_kind in ("invite", "join"):
            n.request_row = requests.get(n.reference)
            n.active = n.request_row is not None
        if n.active and n.action_kind == "friendly":
            n.active = n.reference in challenges
            if n.active:
                n.guest = challenges[n.reference].guest
    return rows


def sections(rows):
    groups = OrderedDict([("Action required", {})])
    for n in rows:
        key = n.url if n.active and n.action_kind == "join" else n.pk
        groups.setdefault(n.section, {}).setdefault(key, []).append(n)
    return [(label, group.values()) for label, group in groups.items() if group]


def respond(user, notice, data):
    from apps.teams import services as teams
    from apps.tournaments import services as tournaments
    kind = notice.action_kind
    decision = data.get("decision")
    if not user.notifications.filter(actionable(user), pk=notice.pk).exists():
        raise ValidationError("This action is no longer available.")
    if kind in ("invite", "join") and decision in ("accept", "decline"):
        row = TeamRequest.objects.get(pk=notice.reference)
        return teams.act(row.team_id, user, decision, {"id": row.pk})
    if kind in ("checkin", "claim") and decision == kind:
        row = TournamentRegistration.objects.get(pk=notice.reference)
        return tournaments.act(row.tournament_id, user, {"action":kind, "team":row.team_id})
    if kind == "score" and decision in ("confirm", "dispute"):
        game = Contest.objects.get(pk=notice.reference)
        return tournaments.act(game.tournament_id, user, {"action": decision, "contest":game.pk,
            "reason":data.get("reason", "")})
    raise ValidationError("Invalid action.")
