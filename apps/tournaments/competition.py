"""Single elimination with a bronze playoff. Call mutations under the event lock."""
from django import forms
from django.core.exceptions import PermissionDenied, ValidationError

from apps.arena import check_image
from apps.moderation.services import (
    ensure_not_banned,
    ensure_players_allowed,
    ensure_team_allowed,
)
from .models import Contest
from .rules import validate_score
from apps.notifications.services.events import notify_tournament


def match_notice(user, game, title, message, **options):
    notify_tournament(user, game.tournament, title, message, category="match",
                      reference=game.pk, anchor="#bracket", **options)


def audience(entry):
    from django.contrib.auth import get_user_model
    from django.db.models import Q
    return get_user_model().objects.filter(Q(pk=entry.team.captain_id) | Q(appearances__entry=entry)).distinct()



def pair(event, stage, entries):
    games = Contest.objects.bulk_create([
        Contest(tournament=event, stage=stage, slot=i // 2, left=entries[i], right=entries[i+1])
        for i in range(0, len(entries), 2)
    ])
    for game in games:
        for side, opponent in ((game.left, game.right), (game.right, game.left)):
            for user in audience(side):
                match_notice(user, game, "Next opponent confirmed", f"{game.label} · {side.team} vs {opponent.team}",
                             email=False, priority="important")


def start(event):
    entries = list(event.registrations.filter(status="accepted").order_by("registered_at", "pk"))
    if len(entries) not in (4, 8, 16, 32) or event.contests.exists():
        raise ValidationError("Check the bracket size or existing results.")
    if event.is_suspended:
        raise ValidationError("This tournament is suspended.")

    for entry in entries:
        ensure_team_allowed(entry.team)
        participants = [entry.team.captain_id, *entry.lineup.values_list("player_id", flat=True)]
        if event.organizer_id in participants:
            raise ValidationError("The organizer cannot participate in their own tournament.")
        ensure_players_allowed(participants)

    pair(event, len(entries), entries)


def result_approved(game):
    # Dispute text is retained; a reviewer records its resolution.
    if not game.reporter_id or not game.reviewer_id:
        return False
    if game.left_score is None or game.right_score is None:
        return False
    return game.left_score != game.right_score


def bracket_complete(event):
    size = event.registrations.filter(status="accepted").count()
    if size not in (4, 8, 16, 32):
        return False
    # Every knockout round, plus the third-place playoff, must be present.
    expected = {(2, 0), (3, 0)}
    while size >= 4:
        expected.update((size, slot) for slot in range(size // 2))
        size //= 2
    for game in event.contests.all():
        key = (game.stage, game.slot)
        if key not in expected or not result_approved(game):
            return False
        expected.remove(key)
    return not expected


def advance(event, stage):
    if event.status != "ongoing":
        return
    if stage > 3 and event.contests.filter(stage__in=[2, 3]).exists():
        stage = 2

    games = list(event.contests.select_related("left", "right").filter(
        stage__in=[2, 3] if stage <= 3 else [stage]))
    if stage <= 3:
        if not bracket_complete(event):
            return
    elif len(games) != stage // 2 or any(not result_approved(game) for game in games):
        return
    winners, losers = [], []
    for game in games:
        a, b = game.left, game.right
        if game.left_score < game.right_score:
            a, b = b, a
        winners.append(a)
        losers.append(b)
    if stage <= 3:
        bronze, champion = winners
        fourth, second = losers
        for place, entry in enumerate([champion, second, bronze, fourth], 1):
            entry.placement = place
            entry.save(update_fields=["placement"])
            if place <= 3:
                for user in audience(entry):
                    notify_tournament(user, event, "Champion" if place == 1 else "Podium finish",
                        f"#{place} · {entry.team} in {event}", priority="achievement",
                        topic="achievement", anchor="#bracket")
        event.status = "completed"
        event.winner_id = champion.team_id
        event.save(update_fields=["status", "winner"])
    else:
        if stage == 4:
            pair(event, 3, losers)
        pair(event, stage // 2, winners)


def permissions(game, user, owner):
    captain = user.pk in (game.left.team.captain_id, game.right.team.captain_id)
    captain = captain and not owner and not user.competition_staff
    game.can_report = captain and not game.reporter_id
    game.can_review = captain and game.reporter_id and user.pk != game.reporter_id and not game.dispute
    game.can_resolve = owner and bool(game.dispute)
    game.can_inspect = owner or captain


def board(event, user):
    if event.status not in ("ongoing", "completed", "cancelled"):
        return []
    games = list(event.contests.select_related("left__team", "right__team"))
    owner = event.organizer_id == user.pk and user.has_perm("tournaments.add_tournament")
    for game in games:
        permissions(game, user, owner)
    return games


def decide(event, user, data, files):
    game = event.contests.select_for_update().filter(pk=data.get("contest")).first()
    if not game or game.reviewer_id or event.status != "ongoing":
        raise ValidationError("This match is unavailable.")
    if event.is_suspended:
        raise ValidationError("This tournament is suspended.")

    for entry in (game.left, game.right):
        ensure_team_allowed(entry.team)
        ensure_not_banned(
            entry.lineup.values_list(
                "player_id",
                flat=True,
            )
        )

    permissions(game, user, event.organizer_id == user.pk and user.has_perm("tournaments.add_tournament"))
    action = data["action"]
    if not {"report": game.can_report, "confirm": game.can_review,
            "dispute": game.can_review, "resolve": game.can_resolve}[action]:
        raise PermissionDenied
    if action == "dispute":
        reason = data.get("reason", "").strip()
        if not 1 <= len(reason) <= 300:
            raise ValidationError("Explain the dispute in up to 300 characters.")
        game.dispute = reason
        game.save(update_fields=["dispute"])
        match_notice(event.organizer, game, "Score disputed", f"{game.left.team} vs {game.right.team} · {reason}",
                     priority="critical", action_kind="resolve")
        return "Result sent to the organizer."
    if action in ("report", "resolve"):
        field = forms.IntegerField(min_value=0, max_value=999)
        game.left_score = field.clean(data.get("left"))
        game.right_score = field.clean(data.get("right"))
    if action in ("report", "resolve", "confirm"):
        validate_score(event, game.stage, game.left_score, game.right_score)
    if action == "report":
        if files.get("proof"):
            check_image(files["proof"])
            game.proof = forms.ImageField().clean(files["proof"])
        game.reporter = user
        game.save()
        opponent = game.right if user.pk == game.left.team.captain_id else game.left
        match_notice(opponent.team.captain, game, "Review match score",
            f"{game.left.team} {game.left_score} – {game.right_score} {game.right.team}",
            priority="important", action_kind="score")
        return "Score submitted for opponent confirmation."
    game.reviewer = user
    game.save()
    for side in (game.left, game.right):
        for member in audience(side):
            won = (game.left_score > game.right_score) == (side == game.left)
            title = "Advanced to the next round" if won and game.stage >= 4 else "Result confirmed"
            match_notice(member, game, title, f"{game.left.team} {game.left_score} – {game.right_score} {game.right.team}",
                         priority="success" if won else "info", email=False)
    advance(event, game.stage)
    return "Result confirmed."
