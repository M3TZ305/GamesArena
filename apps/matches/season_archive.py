"""Version 1 of the season import, shared by the initial migration and seed_season."""
from collections import defaultdict

from django.db.models import Q


def import_season(apps, using="default"):
    registration = apps.get_model("tournaments", "TournamentRegistration")
    archive = apps.get_model("matches", "ArchivedMatch")
    rows = registration.objects.using(using).filter(
        Q(tournament__season_key__startswith="history:")
        | Q(tournament__season_key__startswith="legacy:")
        | Q(tournament__season_key__startswith="headline:"),
        tournament__status="completed", tournament__max_teams=4,
        tournament__rules__icontains="Single elimination with a third-place playoff",
        tournament__contests__isnull=True, tournament__archivedmatch__isnull=True,
        status="accepted",
    ).select_related("tournament", "team").order_by("pk")
    groups = defaultdict(list)
    for row in rows:
        groups[row.tournament_id].append(row)
    pending = []
    for event_id, entries in groups.items():
        event = entries[0].tournament
        if len(entries) != 4 or {e.placement for e in entries} != {1, 2, 3, 4}:
            continue
        if any(e.team.demo_index is None or (e.placement == 1) != (e.team_id == event.winner_id)
               for e in entries):
            continue
        first, second, third, fourth = sorted(entries, key=lambda e: e.placement)
        # Mirror tournaments.results.rounds: headline draws retain registration order.
        draw = entries if event.season_key.startswith("headline:") else [first, second, third, fourth]
        semis = [sorted(pair, key=lambda e: e.placement)
                 for pair in ((draw[0], draw[3]), (draw[1], draw[2]))]
        if any(a.placement > 2 or b.placement < 3 for a, b in semis):
            continue
        for stage, slot, (won, lost) in (
            (4, 0, semis[0]), (4, 1, semis[1]), (3, 0, (third, fourth)), (2, 0, (first, second)),
        ):
            pending.append(archive(tournament_id=event_id, stage=stage, slot=slot,
                                   winner_id=won.pk, loser_id=lost.pk))
    archive.objects.using(using).bulk_create(pending)
    return len(pending)
