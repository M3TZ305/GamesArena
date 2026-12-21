"""Shared all-time record for the participant, public profile and player hub."""
from collections import Counter, defaultdict

from apps.games.models import Game
from apps.matches.models import ArchivedMatch
from .leaderboard import eligible_entries, get_public_entries, outcomes, score_tables, standings, totals


def match_history(entries):
    ids = set(entries.values_list("pk", flat=True))
    history = []
    if not ids:
        return history
    for winner, loser, match in outcomes(entries, ids):
        archived = isinstance(match, ArchivedMatch)
        won = winner in ids
        if archived:
            left, right = match.winner, match.loser
            label = {4: "Semifinal", 3: "Bronze playoff", 2: "Grand final"}[match.stage]
            result = "Win" if won else "Loss"
        else:
            left, right = match.left, match.right
            label = match.label
            result = f"{match.left_score} \u2013 {match.right_score}"
        own, other = (left, right) if left.pk in ids else (right, left)
        history.append(dict(tournament=match.tournament, team=own.team, opponent=other.team,
                            label=label, stage=match.stage, won=won, archived=archived,
                            result=result, left=left.team, right=right.team))
    history.sort(key=lambda row: (row["tournament"].start_date, row["tournament"].pk, -row["stage"]),
                 reverse=True)
    return history


def performance(subject, *, team=False):
    category = "teams" if team else "players"
    entries = eligible_entries().filter(team=subject) if team else eligible_entries().filter(lineup__player=subject)
    if not entries.exists():
        return None
    pk = subject.pk
    visible = set(get_public_entries(category).values_list("pk" if team else "user_id", flat=True))
    # Private players can still inspect their own record without entering public ranks.
    games = defaultdict(lambda: defaultdict(Counter))
    scores, _ = score_tables(team, visible | {pk}, per_game=games)
    if pk not in scores:
        return None

    def rank(table):
        return standings(table).index(pk) + 1 if pk in visible else None

    game_rows = [
        dict(game=game, rank=rank(games[game.pk]), **totals(games[game.pk][pk]))
        for game in Game.objects.filter(pk__in=[key for key, table in games.items() if pk in table]).order_by("name")
    ]
    history = match_history(entries)
    return dict(category=category, rank=rank(scores), games=game_rows, history=history,
                form=history[:5], **totals(scores[pk]))
