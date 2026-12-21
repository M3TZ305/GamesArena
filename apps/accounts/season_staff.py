"""Fictional identities reserved for the local season."""
from collections import Counter

from django.contrib.auth import get_user_model
from django.db.models import Count

from apps.tournaments.models import Tournament


HOSTS = (
    ("nasser.alharbi", "Nasser Alharbi", "1994-03-18", "valorant", "I run regional qualifiers and coordinate captain briefings before each bracket."),
    ("sara.alqahtani", "Sara Alqahtani", "1997-06-29", "fortnite", "I plan duo and squad cups, from roster checks to the final lobby."),
    ("omar.aldosari", "Omar Aldosari", "1993-10-06", "counter-strike-2", "I organize tactical leagues and publish map veto schedules for teams."),
    ("reem.alzahrani", "Reem Alzahrani", "1998-02-21", "overwatch", "I coordinate team check-ins and broadcast schedules for hero shooter events."),
    ("talal.alrashidi", "Talal Alrashidi", "1996-08-14", "rocket-league", "I host weekend series and prepare match rotations for the playoffs."),
    ("layan.almutairi", "Layan Almutairi", "1999-01-15", "league-of-legends", "I manage multi-round leagues and work with captains on match times."),
    ("fahad.alshammari", "Fahad Alshammari", "1992-05-24", "ea-sports-fc", "I run football cups with clear registration windows and score checks."),
    ("dana.alghamdi", "Dana Alghamdi", "1995-12-09", "tekken-8", "I coordinate fighting game brackets and player check-ins on finals day."),
    ("mishal.alkhateeb", "Mishal Alkhateeb", "1996-09-23", "valorant", "I schedule cross-game invitational events and coordinate reserve teams."),
    ("haya.albalawi", "Haya Albalawi", "1998-04-17", "fortnite", "I manage open qualifiers and help first-time teams through registration."),
)
MODERATORS = (
    ("sultan.alotaibi", "Sultan Alotaibi", "1995-01-08", "counter-strike-2", "I review match evidence and follow up on disputed scores."),
    ("joud.alharbi", "Joud Alharbi", "1997-11-22", "overwatch", "I handle conduct reports and help players document harassment."),
    ("mazen.alenezi", "Mazen Alenezi", "1994-07-03", "rocket-league", "I investigate roster violations and duplicate registrations."),
    ("shahad.alsubaie", "Shahad Alsubaie", "1998-05-19", "league-of-legends", "I review team reports and coordinate follow-up with captains."),
    ("turki.alshehri", "Turki Alshehri", "1996-02-26", "tekken-8", "I triage support tickets and review fair play complaints."),
)


def assign_season_hosts():
    """Transfer only seeded captain-owned events. Keep manual assignments and historical results."""
    names = [row[0] for row in HOSTS]
    users = get_user_model().objects.filter(
        username__in=names, groups__name="Organizers", is_active=True,
    ).annotate(load=Count("events"))
    hosts = {u.username: u for u in users if u.email == u.username + "@example.invalid"
             and u.has_perm("tournaments.add_tournament")}
    if not hosts:
        return 0
    pool = [hosts[name] for name in names if name in hosts]
    totals = Counter({u.pk: u.load for u in pool})
    by_status = Counter(Tournament.objects.filter(organizer_id__in=totals.keys()).values_list("organizer_id", "status"))
    pending = Tournament.objects.select_for_update().filter(
        season_key__isnull=False, organizer__player_card__demo_index__isnull=False,
        organizer__groups__name="Player",
    ).order_by("status", "start_date", "pk")
    changed = []
    for event in pending:
        host = min(pool, key=lambda u: (by_status[u.pk, event.status], totals[u.pk]))
        event.organizer_id = host.pk
        totals[host.pk] += 1
        by_status[host.pk, event.status] += 1
        changed.append(event)
    Tournament.objects.bulk_update(changed, ["organizer"])
    return len(changed)
