"""Deterministic local fixtures. Never update or reuse existing accounts."""
from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management import BaseCommand, CommandError, call_command
from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import Profile
from apps.games.models import Game, PlayerGameProfile
from apps.teams.demo_names import CLUBS, identity
from apps.teams.models import PlayerCard, Team, TeamMembership
from apps.tournaments.rules import match_rules
from apps.tournaments.models import Tournament

LEAGUES = [
    ("valorant", "VORTEX:VTX RAVEN:RVN MIRAGE:MRG STRIKE:STK",
     "Controller Duelist Initiator Sentinel Duelist"),
    ("fortnite", "SANDSTORM:SST FROST:FST SKYFALL:SKY HAVOC:HVC", "IGL Fragger Support Flex"),
    ("overwatch", "ECLIPSE:ECL VOLT:VLT TITANS:TTN PULSE:PLS", "Tank Damage Damage Support Support"),
    ("rocket-league", "TURBO:TRB DRIFT:DFT APEX:APX NITRO:NTR", "Striker Defender Flex"),
    ("league-of-legends", "DYNASTY:DYN PHANTOM:PHM REIGN:RGN ORACLE:ORC", "Top Jungle Mid ADC Support"),
    ("counter-strike-2", "SHADOW:SHD VENOM:VNM BLACKOUT:BLK RECOIL:RCL", "IGL AWPer Entry Support Lurker"),
    ("ea-sports-fc", "MAJD:MJD ZENITH:ZNT RIMAL:RML QIMMA:QMA", "Attack Defense"),
    ("tekken-8", "RONIN:RNN FURY:FRY KAIRO:KRO BLAZE:BLZ", "Solo"),
]
COUNTRIES = ["Saudi Arabia", "Kuwait", "Bahrain", "Saudi Arabia", "Qatar", "United Arab Emirates", "Oman"]
MOTTOS = ["We review every round and adapt together.", "Quick calls and patient setups win our games.",
          "Our Friday sessions focus on coordination.", "We practice under pressure and learn from every loss."]


class Command(BaseCommand):
    help = "Create 32 demo teams and 136 demo players in a fresh community."

    def add_arguments(self, parser):
        parser.add_argument("--mode", choices=["competition", "recruitment"], default="competition")

    @transaction.atomic
    def handle(self, *args, **options):
        if PlayerCard.objects.filter(demo_index__isnull=False).exists() or Team.objects.filter(
                demo_index__isnull=False).exists():
            self.stdout.write("Demo community already present. No changes made. Use a fresh database for another mode.")
            return
        call_command("seed_arena", stdout=self.stdout)
        self.now = timezone.now()
        self.number = 0
        for index, (slug, labels, positions) in enumerate(LEAGUES):
            game = Game.objects.get(slug=slug)
            roles = [game.roles.get(name=r) for r in positions.split()]
            mode = game.modes.get(team_size=len(roles), is_active=True)
            squads = []
            for j, label in enumerate(labels.split()):
                legacy, tag = label.split(":")
                name = CLUBS[index * 4 + j]
                if Team.objects.filter(Q(name__iexact=name) | Q(tag__iexact=tag) | Q(slug=legacy.lower())).exists():
                    raise CommandError(f"Team name, slug or tag in use: {name} ({label}). No data changed.")
                number = index * 4 + j + 1
                day = ["Friday", "Saturday", "Friday", "Thursday"][j]
                window = ["Evenings", "Afternoons", "Nights", "Evenings"][j]
                device = game.devices[j % len(game.devices)]
                members = [self.player(game, mode, role, device, day, window) for role in roles]
                team = Team.objects.create(name=name, tag=tag, slug=legacy.lower(), game=game, game_mode=mode, demo_index=number,
                    captain=members[0], platform=device, region="GCC" if j % 2 else "KSA",
                    language="English" if j == 1 else "Arabic", skill=["Competitive","Advanced","Intermediate","Advanced"][j],
                    goal=["events","competitive","casual","competitive"][j], is_recruiting=True, reserve_slots=int(j == 0 and len(roles) > 1),
                    description=f"{name} plays {game} on {day} {window.lower()}. {MOTTOS[j]}")
                founded = self.now - timedelta(days=200 - number * 3)
                Team.objects.filter(pk=team.pk).update(created_at=founded)
                team.schedule.create(day=day, window=window)
                for k, (player, role) in enumerate(zip(members, roles)):
                    seat = team.roster.create(user=player, role=role)
                    TeamMembership.objects.filter(pk=seat.pk).update(joined_at=founded + timedelta(days=k))
                    team.saved_by.add(player)
                note = team.activity.create(message=f"{team} founded.")
                team.activity.filter(pk=note.pk).update(created_at=founded)
                team.activity.create(message="Full squad reached.")
                squads.append(team)
            self.cup(game, mode, squads, index)
            agents = [self.player(game, mode, roles[-1], game.devices[0], "Thursday", "Evenings", True)
                      for _ in range(2)]
            if options["mode"] == "recruitment" and len(roles) > 1:
                team = squads[-1]
                seat = team.roster.exclude(user=team.captain).last()
                seat.user.game_profiles.filter(game=game).update(looking=True)
                seat.delete()
                team.wanted_roles.add(roles[-1])
                team.requests.create(kind="invite", user=agents[0])
                team.requests.create(kind="join", user=agents[1])
                team.activity.create(message=f"Recruiting a {roles[-1]} player.")
        self.stdout.write(self.style.SUCCESS(f"Created 32 teams, {self.number} players and 8 demo cups."))

    def player(self, game, mode, role, device, day, window, looking=False):
        i = self.number
        self.number += 1
        first, alias = identity(i)
        username = alias.lower()
        email = username + "@example.invalid"
        users = get_user_model().objects
        if users.filter(Q(username__iexact=username) | Q(email__iexact=email)).exists():
            raise CommandError(f"Account collision: {username}. No data changed.")
        user = users.create_user(username=username, email=email, password=None, first_name=first,
                                 date_joined=self.now - timedelta(days=230 + i))
        PlayerCard.objects.create(user=user, public=True, demo_index=i+1)
        country = COUNTRIES[i % len(COUNTRIES)]
        Profile.objects.update_or_create(user=user, defaults=dict(gaming_name=alias, country=country,
            bio=f"{game} player from {country}. I play {role} and practice on {day} {window.lower()}."))
        profile = PlayerGameProfile.objects.create(user=user, game=game, alias=alias, preferred_mode=mode,
            platform=device, region="KSA" if country == "Saudi Arabia" else "GCC",
            skill=["Competitive", "Advanced", "Intermediate", "Advanced"][i % 4],
            language="English" if i % 4 == 1 else "Arabic", availability=f"{day} {window.lower()}", looking=looking)
        profile.roles.add(role)
        user.saved_games.add(game)
        return user

    def cup(self, game, mode, teams, index):
        start = self.now - timedelta(days=28 - index * 2)
        event = Tournament.objects.create(game=game, game_mode=mode, title=f"Demo Series {index+1} - {game}",
            organizer=teams[-1].captain, description="Sample event for the community demo.",
            rules="\n".join(match_rules(game.slug, mode.team_size)), max_teams=4, status="completed",
            registration_start=start-timedelta(days=10), registration_end=start-timedelta(days=1),
            start_date=start, end_date=start+timedelta(hours=3))
        Tournament.objects.filter(pk=event.pk).update(created_at=start-timedelta(days=11))
        for team in teams:
            entry = event.registrations.create(team=team, status="accepted", reviewed_at=start-timedelta(days=2))
            event.registrations.filter(pk=entry.pk).update(registered_at=start-timedelta(days=3))
            team.activity.filter(message__startswith="Accepted into ").update(created_at=entry.reviewed_at)
            team.activity.filter(message="Full squad reached.").update(created_at=start-timedelta(days=5))
        event.winner = teams[index % 4]
        event.save(update_fields=["winner"])
        event.winner.activity.filter(message__startswith="Won ").update(created_at=event.end_date)
