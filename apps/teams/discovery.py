from collections import Counter

from django import forms
from django.core.paginator import Paginator
from django.db.models import Count, Exists, F, Max, OuterRef, Prefetch, Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.games.hub import compatibility
from apps.games.models import Game, GameMode, GameRole, PlayerGameProfile as Profile
from apps.accounts.models import User
from apps.tournaments.models import TournamentRegistration
from .models import Team, TeamMembership, TeamRequest


def page(request, items, size=9):
    return Paginator(items, size).get_page(request.GET.get("page"))


class Filters(forms.Form):
    q = forms.CharField(required=False, label="Search", max_length=80,
                        widget=forms.TextInput(attrs={"placeholder": "Team name or tag"}))
    game = forms.ModelChoiceField(Game.objects.filter(is_active=True), to_field_name="slug",
                                  empty_label="All games", required=False)
    mode = forms.ModelChoiceField(GameMode.objects.none(), empty_label="All modes", required=False)
    role = forms.ModelChoiceField(GameRole.objects.none(), empty_label="All roles", required=False)
    platform = forms.ChoiceField(choices=[("", "All platforms")] + Profile.PLATFORMS, required=False)
    region = forms.ChoiceField(choices=[("", "All regions")] + Profile.REGIONS, required=False)
    skill = forms.ChoiceField(choices=[("", "Any level")] + Profile.SKILLS, required=False)
    language = forms.CharField(required=False, max_length=32)
    spots = forms.IntegerField(required=False, min_value=1, max_value=12, label="Minimum vacancies")
    recruiting = forms.BooleanField(required=False, label="Recruiting only")
    sort = forms.ChoiceField(required=False, choices=[("", "Open spots first"), ("newest", "Newest"), ("fit", "Best match"),
        ("active", "Most active"), ("wins", "Most championships"), ("spots", "Most open spots")])

    def __init__(self, data):
        super().__init__(data)
        slug = data.get("game")
        self.fields["role"].queryset = GameRole.objects.filter(
            game__slug=slug,
            is_active=True,
        )
        self.fields["mode"].queryset = GameMode.objects.filter(game__slug=slug, is_active=True)
        if not slug:
            self.fields["role"].disabled = self.fields["mode"].disabled = True


def teams():
    active = TournamentRegistration.objects.filter(team_id=OuterRef("pk"), status__in=["pending", "accepted"],
                                                   tournament__status__in=["open", "closed", "ongoing"])
    return Team.objects.select_related("captain__profile", "captain__player_card", "game", "game_mode").annotate(
        size=Count("roster", distinct=True), wins=Count("titles", distinct=True),
        has_entry=Exists(active), frozen=Exists(active.filter(lineup__isnull=True)), playing=Exists(active.filter(status="accepted", tournament__status="ongoing")),
        vacancies=Coalesce("game_mode__team_size", "game__team_size") + F("reserve_slots") - F("size")
    ).order_by("-created_at", "-pk").prefetch_related("game__roles", "wanted_roles", "schedule", Prefetch("roster", queryset=TeamMembership.objects.select_related(
        "user__profile", "user__player_card", "role").order_by("joined_at", "pk")))


def recruitment_roles(team):
    """Show captain preferences, or derive coverage from active roles in this lineup."""
    roles = team.game_roles
    assigned = Counter(member.role_id for member in team.lineup if member.role_id)
    covered = [role for role in roles if assigned[role.pk]]
    if not team.open:
        return ("Roster roles", covered) if covered else ("Game roles", roles)

    requested = {role.pk for role in team.wanted_roles.all()}
    preferred = [role for role in roles if role.pk in requested]
    if preferred:
        return "Requested roles", preferred
    if team.size >= team.capacity:
        return "Reserve coverage", covered or roles

    # A second damage or support player can still fill a starting slot.
    targets = {}
    if team.game.slug == "overwatch" and team.capacity in (5, 6):
        targets = {"Tank": team.capacity - 4, "Damage": 2, "Support": 2}
    missing = [role for role in roles if assigned[role.pk] < targets.get(role.name, 1)]
    return ("Suggested roles", missing) if missing else ("Game roles", roles)


def decorate(team, user):
    team.lineup = sorted(team.roster.all(), key=lambda m: m.user_id != team.captain_id)
    team.mine = any(m.user_id == user.pk for m in team.lineup)
    team.open = team.is_recruiting and team.vacancies > 0 and not team.frozen and team.game.is_active
    team.state = ("Recruiting reserves" if team.open and team.size >= team.capacity else
                  "In tournament" if team.playing else "Competition lineup locked" if team.frozen else
                  "Full roster" if team.vacancies <= 0 else "Recruiting" if team.open else "Not recruiting")
    team.game_roles = [role for role in team.game.roles.all() if role.is_active]
    team.role_label, team.recruitment_roles = recruitment_roles(team)
    team.seats = range(max(0, team.vacancies))
    return team


def requests_for(user):
    return TeamRequest.objects.filter(Q(user=user) | Q(team__captain=user)).select_related(
        "team__game", "user__profile", "user__player_card").order_by("-created_at", "-pk")


def inbox(request, rows):
    user = request.user
    box = request.GET.get("box", "")
    rules = {"received": Q(user=user, kind="invite"), "sent": Q(user=user, kind="join"),
             "applications": Q(team__captain=user, kind="join"), "invited": Q(team__captain=user, kind="invite")}
    rows = rows.exclude(status="pending") if box == "history" else rows.filter(rules.get(box, Q()), status="pending")
    return {"box": box, "page": page(request, rows), "boxes": [
        ("", "Pending"), ("received", "Invitations"), ("sent", "My applications"),
        ("applications", "Join requests"), ("invited", "Sent invitations"), ("history", "History")]}


def directory(request, scope):
    user = request.user
    signed = user.is_authenticated
    tabs = [("", "All teams"), ("open", "Recruiting")]
    context = {"scope": scope, "tabs": tabs}
    if signed:
        tabs += [("mine", "My teams"), ("fit", "Recommended"), ("players", "Free agents"),
                 ("requests", "Inbox"), ("saved", "Favorites")]
        rows = requests_for(user)
        context["pending"] = rows.filter(status="pending").filter(
            Q(kind="invite", user=user) | Q(kind="join", team__captain=user)).count()
        if scope == "requests":
            return {**context, **inbox(request, rows)}
        if scope == "players":
            return {**context, **agents(request)}
    all_teams = teams().filter(game__is_active=True)
    if signed:
        all_teams = all_teams.annotate(saved=Exists(user.saved_teams.filter(pk=OuterRef("pk"))),
            applied=Exists(user.team_requests.filter(team_id=OuterRef("pk"), status="pending")))
    opened = all_teams.filter(is_recruiting=True, vacancies__gt=0, frozen=False)
    context.update(total=all_teams.count(), recruiting=opened.count())
    mine = all_teams.filter(pk__in=user.teams.values("pk")) if signed else all_teams.none()
    if not scope and not request.GET:
        hero = (mine.filter(captain=user).first() or mine.first()) if signed else None
        hero = hero or opened.order_by("-vacancies", "-wins", "pk").first() or all_teams.order_by("-wins", "-created_at").first()
        if hero:
            context["hero"] = decorate(hero, user)
            context["next_entry"] = upcoming(hero).first()
            if hero.captain_id == user.pk:
                context["waiting"] = hero.requests.filter(status="pending", kind="join").count()
        elif signed:
            context["favorites"] = user.saved_games.filter(is_active=True)[:4]
            context["picks"] = opened.filter(game__in=user.saved_games.all())[:3]
    items = {"mine": mine, "open": opened, "fit": opened}.get(scope, all_teams)
    if scope == "saved":
        items = items.filter(saved=True)
    form = Filters(request.GET)
    context["filters"] = form
    if not form.is_valid():
        context["page"] = page(request, [])
        return context
    data = form.cleaned_data
    if data["recruiting"] or data["spots"]:
        items = items.filter(is_recruiting=True, vacancies__gte=data["spots"] or 1, frozen=False)
    if data["q"]:
        items = items.filter(Q(name__icontains=data["q"]) | Q(tag__icontains=data["q"]))
    for key in ("game", "skill", "platform", "region", "language"):
        if data[key]:
            if key == "platform":
                supported = [g.pk for g in Game.objects.filter(is_active=True) if data[key] in g.devices]
                items = items.filter(Q(platform=data[key]) | Q(platform="", game_id__in=supported))
            else:
                items = items.filter(**{key + ("__iexact" if key == "language" else ""): data[key]})
    if data["mode"]:
        items = items.filter(Q(game_mode=data["mode"]) | Q(game_mode=None, game__team_size=data["mode"].team_size))
    if data["role"]:
        items = items.filter(is_recruiting=True, vacancies__gt=0, frozen=False)
    if signed:
        context["checks"] = user.attendance_set.filter(round__current=True, answer="pending",
            round__entry__status="accepted", round__entry__team__members=user,
            round__entry__tournament__status__in=["open","closed"],
            round__entry__tournament__start_date__gt=timezone.now()).select_related(
                "round__entry__team", "round__entry__tournament")[:5]
    order = data["sort"]
    if not order:
        items = items.order_by("-is_recruiting", "-vacancies", "-created_at", "-pk")
    elif order == "active":
        items = items.annotate(last=Coalesce(Max("activity__created_at"), F("created_at"))).order_by("-last","pk")
    elif order == "wins":
        items = items.order_by("-wins", "pk")
    elif order == "spots":
        items = items.filter(is_recruiting=True, frozen=False, vacancies__gt=0).order_by("-vacancies", "pk")
    profiles = {p.game_id: p for p in user.game_profiles.select_related("preferred_mode").prefetch_related(
        "roles")} if signed else {}
    ranked = scope == "fit" or order == "fit"
    if scope == "fit":
        items = items.filter(game_id__in=profiles).exclude(pk__in=mine.values("pk"))
    if not ranked and not data["role"]:
        context["page"] = page(request, items)
        items = context["page"].object_list
    results = []
    for team in items:
        decorate(team, user)
        if data["role"] and data["role"] not in team.recruitment_roles:
            continue
        if team.game_id in profiles and team.open and not team.mine:
            team.score, team.reasons = compatibility(profiles[team.game_id], team)
        if scope != "fit" or (getattr(team, "score", 0) or 0) > 0:
            results.append(team)
    if ranked:
        results.sort(key=lambda t: -(getattr(t, "score", None) or 0))
    if ranked or data["role"]:
        context["page"] = page(request, results)
    return context


def upcoming(team):
    return team.registrations.filter(status="accepted", tournament__status__in=["open","closed"],
        tournament__start_date__gt=timezone.now()).select_related("tournament").order_by("tournament__start_date")


def agents(request, team=None):
    players = Profile.objects.filter(looking=True, user__is_active=True, game__is_active=True).exclude(
        user__groups__name__in=User.COMPETITION_STAFF).exclude(user=request.user).select_related("game", "preferred_mode", "user__profile", "user__player_card").prefetch_related("roles")
    if team:
        players = players.filter(game=team.game).exclude(user__in=team.members.all()).filter(
            Q(preferred_mode=None) | Q(preferred_mode__team_size=team.capacity))
        invited = set(team.requests.filter(status="pending").values_list("user_id", flat=True))
    elif request.GET.get("game"):
        players = players.filter(game__slug=request.GET["game"])
    if request.GET.get("role", "").isdigit() and len(request.GET["role"]) < 10 and request.GET["role"].isascii():
        players = players.filter(roles=request.GET["role"])
    if request.GET.get("q"):
        query = request.GET["q"][:80]
        players = players.filter(Q(alias__icontains=query) | Q(user__username__icontains=query) |
                                 Q(user__player_card__public=True, user__profile__gaming_name__icontains=query))
    players = players.order_by("-updated_at")
    if team:
        players = list(players)
        for player in players:
            player.sent = player.user_id in invited
            player.score, player.reasons = compatibility(player, team)
        players.sort(key=lambda p: -(p.score or 0))
    results = page(request, players)
    if not team:
        led = list(teams().filter(captain=request.user, frozen=False, vacancies__gt=0, game__is_active=True))
        for player in results.object_list:
            player.options = [t for t in led if t.game_id == player.game_id and (
                not player.preferred_mode_id or t.capacity == player.preferred_mode.team_size)]
    return {"players": results, "games": Game.objects.filter(is_active=True)}
