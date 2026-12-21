"""A local simulation. Never assign results to user-created events or real participants."""
from datetime import timedelta
from random import Random
from time import sleep

from django.apps import apps
from django.conf import settings
from django.core.management import BaseCommand, CommandError
from django.db import connection, transaction
from django.utils import timezone
from django.utils.text import slugify

from apps.accounts.season_staff import assign_season_hosts
from apps.matches.season_archive import import_season
from apps.teams.models import PlayerCard, Team
from apps.tournaments.models import Tournament

# Circuit, event names, format, standard purse (SAR).
CIRCUITS = {
    "valorant": ("VALORANT", "Spike Rush|Clutch Point|Radiant|Last Defuse",
                 "Map veto before each series. Best of three maps, with overtime enabled.", 12000),
    "fortnite": ("Fortnite", "Storm Surge|Victory Crown|Zero Build|Final Circle",
                 "Head-to-head survival heats. Placement breaks ties on eliminations.", 9000),
    "overwatch": ("Overwatch", "Payload|Overtime|Control Point|Push",
                  "Role queue with two supports, two damage players and a tank. First to three maps.", 10000),
    "rocket-league": ("Rocket League", "Overdrive|Aerial|Boost|Supersonic",
                      "Five-minute games with sudden-death overtime. Best of five, best of seven in the final.", 6000),
    "league-of-legends": ("League of Legends", "Rift|Baron|Dragon Soul|Nexus",
                          "Tournament draft on Summoner’s Rift. Alternate side selection in a best-of-three series.", 15000),
    "counter-strike-2": ("CS2", "Overtime|Clutch|Defuse|Pistol Round",
                         "Map veto followed by MR12 with overtime. Best of three in the final.", 12000),
    "ea-sports-fc": ("EA SPORTS FC", "Golden Goal|Extra Time|Ultimate XI|Title Race",
                     "Six-minute halves. Extra time and penalties decide drawn fixtures.", 5000),
    "tekken-8": ("TEKKEN 8", "Iron Fist|Heat Smash|Perfect Round|Rage Art",
                 "First to three games. Only the loser may change character between games.", 3000),
}
STAGES = ("Kickoff", "Invitational", "Open", "Cup", "Showdown", "Challenge", "Masters",
          "Championship", "Trophy", "Finals")
PAST = (86, 78, 70, 63, 55, 47, 39, 32, 10, 5)


def announce(event, body, when):
    post = event.announcements.create(body=body)
    event.announcements.filter(pk=post.pk).update(created_at=when)


def enroll(event, teams, when, reserves=()):
    for index, team in enumerate(teams):
        stamp = when + timedelta(minutes=7*index)
        checked = event.start_date - timedelta(minutes=40-index) if event.start_date <= timezone.now() else None
        entry = event.registrations.create(team=team, status="accepted", reviewed_at=stamp, checked_in_at=checked)
        event.registrations.filter(pk=entry.pk).update(registered_at=stamp-timedelta(minutes=4))
        if index < len(reserves):
            # Guest players belong to this historical lineup only.
            seat = entry.lineup.order_by("captain", "pk").first()
            seat.player = reserves[index].user
            seat.save(update_fields=["player"])
        players = entry.lineup.select_related("player").order_by("pk")
        roster = ", ".join(f"{s.player.username} ({s.role or 'Flex'})" for s in players)
        team.activity.filter(message__startswith=f"Accepted into {event}. Lineup:").update(
            created_at=stamp, message=f"Accepted into {event}. Lineup: {roster}")


def seed_historical_results(event, entries, champion):
    Random(event.season_key).shuffle(entries)
    entries.sort(key=lambda r: r.team_id != champion.pk)
    for place, row in enumerate(entries, 1):
        row.placement = place
        row.save(update_fields=["placement"])
    event.status = "completed"
    event.winner = entries[0].team
    event.save(update_fields=["status", "winner"])
    event.winner.activity.filter(message=f"Won {event}.").update(created_at=event.end_date)
    announce(event, f"{event.winner} take the title. {entries[1].team} finish second and "
             f"{entries[2].team} win the third-place playoff.", event.end_date)


def create_event(key, teams, start, title, pool, fee, status, *, duration=4, mode=None, old=None):
    game = teams[0].game
    mode = mode or teams[0].game_mode
    event = old or Tournament(game=game, game_mode=mode, organizer=teams[-1].captain)
    event.season_key = key
    event.title = title
    event.slug = slugify(title) if old else ""
    event.status = status
    event.description = (f"{mode.name} competition for {game} teams across the Gulf. "
                         f"The top three share {pool:,} SAR in virtual prizes. All times are Riyadh local time.")
    event.rules = (CIRCUITS[game.slug][2] + " Single elimination with a third-place playoff. "
                   "Captains must check in before the draw. Keep the approved lineup throughout the event.")
    event.max_teams = 4
    event.region = "gcc"
    event.platform = game.platform
    event.prize_pool = pool
    event.entry_fee = fee
    event.featured = status == "ongoing"
    event.start_date = start
    event.end_date = start + timedelta(hours=duration)
    event.created_at = start - timedelta(days=16)
    event.registration_start = start - timedelta(days=8)
    event.registration_end = start - timedelta(hours=4)
    event.check_in_start = start - timedelta(hours=1)
    event.check_in_end = start - timedelta(minutes=10)
    event.save()
    for place, percent in enumerate((55, 30, 15), 1):
        event.prizes.create(place=place, amount=pool*percent//100)
    announce(event, f"Captains: confirm your {mode.name} lineup in the hour before kickoff. "
             "Check-in closes ten minutes before the first round.", event.created_at)
    return event


class Command(BaseCommand):
    help = "Build or advance the local competition season. Requires the full competition community."

    def add_arguments(self, parser):
        parser.add_argument("--watch", action="store_true", help="Refresh the local season every five minutes.")

    def handle(self, **options):
        if not settings.DEBUG or connection.vendor != "sqlite":
            raise CommandError("This simulation is restricted to local SQLite development.")
        while True:
            self.sync()
            if not options["watch"]:
                return
            sleep(300)

    @transaction.atomic
    def sync(self):
        now = timezone.localtime()
        anchor = now.replace(hour=19, minute=0, second=0, microsecond=0)
        local = Tournament.objects.filter(season_key__isnull=False)
        initial = not local.exists()
        # Live events advance only through reviewed matches, even after end_date.
        for event in local.filter(status__in=["open", "closed"], start_date__lte=now):
            rows = list(event.registrations.filter(status="accepted").select_related("team").order_by("pk"))
            if event.contests.exists() or event.registrations.filter(team__demo_index=None).exists() or event.registrations.filter(
                    lineup__player__player_card__demo_index=None, status="accepted").exists():
                continue
            if len(rows) != 4:
                event.status = "cancelled"
                event.save(update_fields=["status"])
                announce(event, "The required four teams were not confirmed.", now)
            else:
                event.status = "ongoing"
                event.save(update_fields=["status"])
        keys = set(local.values_list("season_key", flat=True))
        for index, (slug, (game_name, titles, _, base)) in enumerate(CIRCUITS.items()):
            teams = list(Team.objects.filter(game__slug=slug, demo_index__isnull=False).select_related(
                "game", "game_mode", "captain").prefetch_related("roster__user__player_card").order_by("demo_index"))
            if len(teams) != 4 or any(len(t.roster.all()) < t.capacity or
                    any(not getattr(getattr(m.user, "player_card", None), "demo_index", None) for m in t.roster.all())
                    for t in teams):
                if initial:
                    raise CommandError(f"Expected four full local squads for {slug}. No changes made.")
                continue
            names = titles.split("|")
            if initial:
                self.history(teams, index, game_name, names, base, anchor)
            # Two-day headline events alternate across games. Open cups follow an eight-day cadence.
            cycle = local.filter(game=teams[0].game, season_key__startswith="headline:").order_by("-start_date").first()
            if not cycle:
                start = anchor - timedelta(days=1) if index % 2 == 0 else anchor + timedelta(days=1)
            else:
                start = cycle.start_date.astimezone(now.tzinfo)
                while start + timedelta(days=2) <= now:
                    start += timedelta(days=4)
            key = f"headline:{slug}:{start.date()}"
            if key not in keys:
                title = f"{game_name} · {names[2]} Masters | {start:%d %b %Y}"
                event = create_event(key, teams, start, title, base*3, 0,
                                     "ongoing" if start <= now else "closed", duration=48)
                enroll(event, teams, start-timedelta(days=3))
                announce(event, "Draw confirmed. The opening round pairs seeds 1 and 4, then 2 and 3.",
                         start-timedelta(hours=6))
            for scheduled in local.filter(game=teams[0].game, status="open", registration_start__lte=now,
                                          start_date__gt=now, season_key__startswith="open:"):
                if scheduled.capacity != teams[0].capacity or scheduled.registrations.filter(team__demo_index=None).exists():
                    continue
                taken = set(scheduled.registrations.values_list("team_id", flat=True))
                target = 4 if now >= scheduled.registration_end else 1+index%3
                remaining = [t for t in teams[:target] if t.pk not in taken]
                if remaining:
                    enroll(scheduled, remaining, min(now, scheduled.registration_end)-timedelta(minutes=40))
            for scheduled in local.filter(game=teams[0].game, status__in=["open", "closed"],
                                          check_in_start__lte=now, check_in_end__gt=now):
                scheduled.registrations.filter(status="accepted", team__demo_index__isnull=False,
                                               checked_in_at=None).update(checked_in_at=now)
            first = local.filter(game=teams[0].game, season_key__startswith="open:").order_by("start_date").first()
            kickoff = first.start_date.astimezone(now.tzinfo) if first else anchor+timedelta(days=2+2*(index%2), minutes=15*index)
            while kickoff - timedelta(hours=4) <= now:
                kickoff += timedelta(days=8)
            for offset in (0, 8):
                start = kickoff + timedelta(days=offset)
                key = f"open:{slug}:{start.date()}"
                if key in keys:
                    continue
                mode = teams[0].game_mode
                if slug == "fortnite" and offset:
                    mode = teams[0].game.modes.get(team_size=2)
                title = f"{game_name} · {names[1]} {mode.name} Open | {start:%d %b %Y}"
                event = create_event(key, teams, start, title, base*(1+index%2), (0, 50, 100, 0)[index%4],
                                     "open", mode=mode)
                if event.accepting and mode.team_size == teams[0].capacity:
                    enroll(event, teams[:1+index%3], now-timedelta(hours=1))
        import_season(apps)
        assign_season_hosts()
        self.stdout.write(f"Season synchronized: {local.count()} events.")

    def history(self, teams, index, name, names, base, anchor):
        game = teams[0].game
        reserves = list(PlayerCard.objects.filter(demo_index__isnull=False, user__teams=None,
            user__game_profiles__game=game).select_related("user").order_by("demo_index"))
        old = Tournament.objects.filter(game=game, title=f"Demo Series {index+1} - {game}",
            organizer=teams[-1].captain, status="completed", description="Sample event for the community demo.",
            prize_pool=0).first()
        if old:
            if set(old.registrations.values_list("team_id", flat=True)) != {t.pk for t in teams} or old.prizes.exists():
                raise CommandError("The original tournament has been customized. No changes made.")
            previous = old.title
            event = create_event("legacy:"+old.slug, teams, old.start_date,
                f"{name} · {names[3]} Invitational", base*2, 0, "completed", old=old)
            for team in teams:
                for log in team.activity.filter(message__contains=previous):
                    log.message = log.message.replace(previous, event.title)
                    log.save(update_fields=["message"])
            event.registrations.update(checked_in_at=event.start_date-timedelta(minutes=30))
            seed_historical_results(event, list(event.registrations.select_related("team").order_by("pk")), event.winner)
        for n, days in enumerate(PAST):
            start = anchor - timedelta(days=days) + timedelta(minutes=30*(index%4))
            title = f"{name} · {names[n%4]} {STAGES[n]}"
            pool = base * (1, 2, 1, 2, 3, 1, 2, 4, 2, 5)[n]
            event = create_event(f"history:{game.slug}:{n}", teams, start, title, pool,
                                 (0, 50, 0, 100, 150)[n%5], "completed")
            enroll(event, teams, start-timedelta(days=3), reserves if n in (1, 4, 6) else ())
            # Rotate the strongest club by game, with different title counts for the other seeds.
            winner = teams[(index + (0, 1, 0, 2, 1, 0, 3, 0, 1, 0)[n]) % 4]
            seed_historical_results(event, list(event.registrations.select_related("team").order_by("pk")), winner)
