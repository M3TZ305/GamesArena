"""Award virtual season prizes only from finalized positions and approved lineups."""
from collections import Counter
from decimal import Decimal

from .models import TournamentPrize


def award_totals(entries):
    prizes = {(p.tournament_id, p.place): p.amount for p in TournamentPrize.objects.filter(
        tournament_id__in=[e.tournament_id for e in entries if e.placement],
        tournament__status="completed", tournament__season_key__isnull=False)}
    places = Counter()
    total = Decimal(0)
    for entry in entries:
        if entry.placement:
            places[entry.placement] += 1
        entry.award = prizes.get((entry.tournament_id, entry.placement), 0)
        total += entry.award
    return {"podiums": sum(places[i] for i in (1, 2, 3)), "silver": places[2],
            "bronze": places[3], "total": total}


def player_record(seats):
    rows = [s.entry for s in seats if s.entry.tournament.status == "completed"]
    result = award_totals(rows)
    result["total"] = Decimal(0)
    result["finished"] = len(rows)
    result["rate"] = round(100 * sum(row.team_id == row.tournament.winner_id for row in rows) / len(rows)) if rows else 0
    for seat in seats:
        if getattr(seat.entry, "award", 0) and seat.lineup_size:
            seat.share = (seat.entry.award / seat.lineup_size).quantize(Decimal("0.01"))
            result["total"] += seat.share
    return result


def projected_order(event, entries):
    """Resolve the two seeded semifinals before the local final and bronze playoff."""
    from random import Random

    random = Random(event.season_key)
    left, right = [entries[0], entries[3]], [entries[1], entries[2]]
    random.shuffle(left)
    random.shuffle(right)
    finalists, bronze = [left[0], right[0]], [left[1], right[1]]
    random.shuffle(finalists)
    random.shuffle(bronze)
    return finalists + bronze


def rounds(event, rows, now):
    if len(rows) != 4 or not event.end_date:
        return []
    done = event.status == "completed"
    ordered = rows if done else projected_order(event, rows)
    first, second, third, fourth = [row.team for row in ordered]
    half = event.start_date + (event.end_date - event.start_date) / 2
    if done and not event.season_key.startswith(("headline:", "open:")):
        semis = [(first, fourth), (second, third)]
    else:
        rows = sorted(rows, key=lambda row: row.pk)
        semis = [(rows[0].team, rows[3].team), (rows[1].team, rows[2].team)]
    matches = []
    for i, (a, b) in enumerate(semis, 1):
        winner = next(t for t in (a, b) if t in (first, second)) if done or now >= half else None
        matches.append((f"Semifinal {i}", event.start_date, a, b, winner))
    for name, a, b in [("Bronze playoff", third, fourth), ("Grand final", first, second)]:
        if not done and now < half:
            a = b = None
        elif not done and a.pk > b.pk:
            a, b = b, a
        matches.append((name, half, a, b, a if done else None))
    return matches
