"""Recent confirmed scores and completed season brackets for the player's lineup."""
from collections import defaultdict

from apps.tournaments.models import TournamentRegistration
from apps.tournaments.results import rounds


def recent_matches(matches, results, now, limit=6):
    confirmed = matches.filter(
        reviewer__isnull=False, left_score__isnull=False, right_score__isnull=False,
        tournament__status__in=("ongoing", "completed"),
    ).order_by("-tournament__start_date", "-tournament_id", "stage", "slot")[:limit]
    history = [
        dict(tournament=m.tournament, left=m.left.team, right=m.right.team,
             label=m.label, result=f"{m.left_score} – {m.right_score}")
        for m in confirmed
    ]
    # Legacy season draws have recorded placements but no numeric scores.
    season = [row for row in results if row.tournament.season_key][:limit]
    if season:
        draws = defaultdict(list)
        entries = TournamentRegistration.objects.filter(
            tournament_id__in=[row.tournament_id for row in season],
            tournament__contests__isnull=True, status="accepted",
        ).select_related("team").order_by("placement", "pk")
        for entry in entries:
            draws[entry.tournament_id].append(entry)
        for row in season:
            rows = draws[row.tournament_id]
            if [r.placement for r in rows] != [1, 2, 3, 4]:
                continue
            for label, _, left, right, winner in reversed(rounds(row.tournament, rows, now)):
                if row.team_id in (left.pk, right.pk):
                    history.append(dict(tournament=row.tournament, left=left, right=right,
                                        label=label, result="Win" if winner.pk == row.team_id else "Loss"))
    history.sort(key=lambda m: (m["tournament"].start_date, m["tournament"].pk), reverse=True)
    return history[:limit]
