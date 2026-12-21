"""Read models for game discovery, activity and team matching."""
from collections import Counter
from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models import Case, Count, F, Q, Sum, When
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.teams.models import Team, TeamMembership
from apps.accounts.models import User
from apps.tournaments.models import Tournament, TournamentRegistration

from .catalog import GAME_ABOUT
from .models import Game, PlayerGameProfile


def page(request, rows, size=8):
    return Paginator(rows, size).get_page(request.GET.get("page"))


def recruiting():
    return Team.objects.filter(is_recruiting=True).annotate(size=Count("members")).filter(
        size__lt=Coalesce("game_mode__team_size", "game__team_size") + F("reserve_slots")
    )


def totals(rows, field="game_id", unique=None):
    return dict(rows.order_by().values(field).annotate(
        total=Count(unique or "pk", distinct=True)
    ).values_list(field, "total"))


def collection(user):
    now = timezone.now()
    since = now - timedelta(days=7)
    games = Game.objects.prefetch_related("modes")
    if not user.has_perm("games.change_game"):
        games = games.filter(is_active=True)
    public = Tournament.objects.exclude(status__in=["draft", "cancelled"])
    available = public.filter(status="open", game__is_active=True, registration_start__lte=now,
                              registration_end__gt=now).annotate(
        filled=Count("registrations", filter=Q(registrations__status="accepted"))
    ).filter(filled__lt=F("max_teams"))
    opened = Counter(available.values_list("game_id", flat=True))
    live = totals(public.filter(status="ongoing"))
    new = totals(public.filter(created_at__gte=since))
    entries = totals(TournamentRegistration.objects.filter(
        registered_at__gte=since, status__in=["accepted", "pending"], tournament__in=public,
    ), "tournament__game_id")
    count = totals(Team.objects.all())
    fresh = totals(Team.objects.filter(created_at__gte=since))
    spots = Counter(recruiting().values_list("game_id", flat=True))
    players = totals(TeamMembership.objects.all(), "team__game_id", "user_id")
    followers = totals(Game.saved_by.through.objects.all())
    saved, joined, led, played = set(), set(), set(), set()
    if user.is_authenticated:
        saved = set(user.saved_games.values_list("pk", flat=True))
        joined = set(user.teams.values_list("game_id", flat=True))
        led = set(user.led_teams.values_list("game_id", flat=True))
        played = set(public.filter(registrations__lineup__player=user, registrations__status="accepted")
                     .values_list("game_id", flat=True))
    games = list(games)
    interests = [g for g in games if g.pk in saved | joined | played]
    genres = Counter(g.category for g in interests)
    sizes = {m.team_size for g in interests for m in g.modes.all() if m.is_active}
    for game in games:
        key = game.pk
        game.open_count = opened[key]
        game.live = live.get(key, 0)
        game.squads = count.get(key, 0)
        game.recruiting_count = spots[key]
        game.player_count = players.get(key, 0)
        game.fans = followers.get(key, 0)
        game.activity = entries.get(key, 0) + fresh.get(key, 0) + new.get(key, 0)
        game.mine = key in joined | played
        game.saved = key in saved
        game.member_label = "Captain" if key in led else "Member" if key in joined else "Explore teams"
        game.formats = [mode for mode in game.modes.all() if mode.is_active]
        game.relevance = genres[game.category] * 4 + (2 if key in played | joined else 0)
        if any(mode.team_size in sizes for mode in game.formats):
            game.relevance += 1
        game.state = ("Archived" if not game.is_active else "Live now" if game.live else
                      "Trending" if game.activity >= 3 else "Active" if opened[key] else
                      "Recruiting" if spots[key] else "No events")
    return games


def discover(request):
    user, query = request.user, request.GET
    games = collection(user)
    active = [g for g in games if g.is_active]
    favorites = [g for g in active if g.saved]
    ranked = sorted(active, key=lambda g: (g.activity, g.live, g.open_count, g.fans, g.pk), reverse=True)
    suggested = sorted((g for g in ranked if not g.saved and g.relevance), key=lambda g: -g.relevance)[:3]
    mine = set(user.game_profiles.values_list("game_id", flat=True)) if user.is_authenticated else set()
    groups = {
        "": ("All games", games),
        "trending": ("Trending", [g for g in ranked if g.activity >= 3]),
        "open": ("Open tournaments", [g for g in active if g.open_count]),
        "recruiting": ("Recruiting", [g for g in active if g.recruiting_count]),
        "live": ("Live", [g for g in active if g.live]),
    }
    if user.is_authenticated:
        groups["mine"] = ("My games", [g for g in active if g.mine or g.pk in mine])
        groups["saved"] = ("Favorites", favorites)
    scope = query.get("scope", "")
    rows = groups.get(scope, ("", []))[1]
    term = query.get("q", "").casefold().strip()
    if term:
        rows = [g for g in rows if term in g.name.casefold()]
    if genre := query.get("category"):
        rows = [g for g in rows if g.category == genre]
    if platform := query.get("platform"):
        rows = [g for g in rows if g.platform == platform or platform in g.devices]
    if size := query.get("size"):
        rows = [g for g in rows if str(g.team_size) == size or any(str(m.team_size) == size for m in g.formats)]
    sorts = {"activity": lambda g: -g.activity, "popular": lambda g: -g.fans, "az": lambda g: g.name.casefold()}
    if query.get("sort") in sorts:
        rows = sorted(rows, key=sorts[query["sort"]])
    sizes = sorted({g.team_size for g in active} | {m.team_size for g in active for m in g.formats})
    filters = [
        ("category", "All genres", Game.Genre.choices),
        ("platform", "Platform", [(d, d) for d in sorted({d for g in active for d in g.devices})] + [("cross", "Cross-platform"), ("console", "Console")]),
        ("size", "Roster size", [(str(n), f"{n} player{'s' if n > 1 else ''}") for n in sizes]),
        ("sort", "Sort by", [("activity", "Most active"), ("popular", "Most followed"), ("az", "A to Z")]),
    ]
    filtered = any(query.values())
    updates = []
    if favorites and not filtered:
        ids = [g.pk for g in favorites]
        now = timezone.now()
        for event in Tournament.objects.filter(game_id__in=ids, status__in=["open", "closed"],
                                                start_date__gt=now).select_related("game")[:6]:
            updates.append((event, event.game, event.phase, event.start_date))
        for team in recruiting().filter(game_id__in=ids).select_related("game").order_by("-created_at")[:4]:
            updates.append((team, team.game, "Recruiting", team.created_at))
    return {
        "recent": recent(request) if not filtered else [], "slides": ranked[:4] if not filtered else [], "favorites": favorites if not filtered else [],
        "updates": updates, "suggested": suggested if not filtered else [], "scope": scope,
        "page": page(request, rows), "tabs": [(k, label, len(items)) for k, (label, items) in groups.items()
            if k == scope or not k or (items and (k not in ("trending", "open") or len(items) < len(active)))],
        "filters": [(key, label, options, query.get(key)) for key, label, options in filters],
    }


def compatibility(profile, team):
    """Score only comparable player and team preferences."""
    import re

    rules = []
    if profile.preferred_mode_id:
        rules.append(("Mode", 15, profile.preferred_mode.team_size == team.capacity))
    wanted = {role.pk for role in team.wanted_roles.all()}
    roles = {role.pk for role in profile.roles.all()}
    if wanted and roles:
        rules.append(("Role", 30, bool(wanted & roles)))
    for field, weight in (("skill", 25), ("goal", 10)):
        value = getattr(team, field)
        if value and getattr(profile, field):
            rules.append((field.title(), weight, getattr(profile, field).casefold() == value.casefold()))
    slots = list(team.schedule.all())
    if slots:
        words = set(re.findall("[a-z]+", profile.availability.lower()))
        windows = {w.lower() for _, w in slots[0].WINDOWS if w.lower() in words or w.lower()[:-1] in words}
        days = {d.lower() for _, d in slots[0].DAYS if d.lower() in words or d.lower()+"s" in words}
        if days or windows:
            rules.append(("Play time", 20, any((not days or s.day.lower() in days) and
                          (not windows or s.window.lower() in windows) for s in slots)))
    team.fit_coverage = len(rules)
    if len(rules) < 2:
        return None, []
    matched = sum(weight for _, weight, ok in rules if ok)
    return round(100 * matched / sum(w for _, w, _ in rules)), [label for label, _, ok in rules if ok]


def hub(request, game):
    user = request.user
    tab = request.GET.get("tab", "overview")
    if tab not in ("overview", "teams", "players", "tournaments", "champions", "leaders", "info"):
        tab = "overview"
    events = game.tournaments.exclude(status__in=["draft", "cancelled"]).select_related("game_mode", "game")
    teams = game.teams.select_related("game_mode", "game").prefetch_related("wanted_roles", "schedule").annotate(
        size=Count("members")).order_by("-created_at")
    positions = recruiting().filter(game=game).select_related("game", "game_mode").prefetch_related("wanted_roles", "schedule")
    profile = game.players.filter(user_id=user.pk).select_related("preferred_mode").prefetch_related("roles").first()
    context = {"game": game, "tab": tab, "profile": profile,
               "sections": [("overview", "Overview"), ("tournaments", "Tournaments"), ("teams", "Teams"),
                            ("players", "Find teammates"), ("leaders", "Leaderboard"),
                            ("champions", "Champions"), ("info", "About the game")],
               "pool": events.aggregate(total=Sum("prize_pool"))["total"] or 0,
               "events": events.filter(status__in=["open", "ongoing", "closed"])[:4],
               "teams": positions.order_by("-created_at")[:4]}
    if tab == "info":
        context["intro"], context["gameplay"] = GAME_ABOUT.get(game.slug, (game.description, ""))
    if tab == "overview":
        context.update(overview(user, game, profile, positions, events))
    if tab == "teams":
        if request.GET.get("open"):
            teams = positions.order_by("-created_at")
        if profile:
            teams = list(teams)
            for team in teams:
                if team.is_recruiting and team.size < team.roster_limit and team.captain_id != user.pk:
                    team.score, team.reasons = compatibility(profile, team)
            teams.sort(key=lambda t: -(getattr(t, "score", None) or 0))
        context["page"] = page(request, teams)
    if tab == "players" and user.is_authenticated:
        players = game.players.filter(looking=True, user__is_active=True).exclude(
            user__groups__name__in=User.COMPETITION_STAFF).exclude(user=user).prefetch_related(
            "roles").select_related("preferred_mode", "user__profile", "user__player_card").order_by("-updated_at")
        for key in ("platform", "skill", "region"):
            if value := request.GET.get(key):
                players = players.filter(**{key: value})
        if role := request.GET.get("role"):
            players = players.filter(roles__name=role)
        context.update(page=page(request, players), led=positions.filter(captain=user),
                       options=[(key, choices, request.GET.get(key)) for key, choices in (
                           ("platform", PlayerGameProfile.PLATFORMS), ("skill", PlayerGameProfile.SKILLS),
                           ("region", PlayerGameProfile.REGIONS))])
    if tab == "tournaments":
        context["page"] = page(request, events.order_by(
            Case(When(status="ongoing", then=0), When(status="completed", then=2), default=1),
            Case(When(status="completed", then="start_date")).desc(), "start_date", "pk"))
    if tab == "champions":
        context["page"] = page(request, events.filter(status="completed", winner__isnull=False)
                               .select_related("winner").order_by("-start_date"))
    if tab == "leaders":
        context["page"] = page(request, game.teams.annotate(
            wins=Count("titles", filter=Q(titles__status="completed", titles__game=game))
        ).filter(wins__gt=0).order_by("-wins", "name"))
    return context


def recent(request):
    keys = request.get_signed_cookie("recent_games", default="", max_age=30*86400).split("|")[:4]
    games = Game.objects.filter(is_active=True, slug__in=keys).in_bulk(field_name="slug")
    return [games[k] for k in keys if k in games]


def prize_totals():
    return dict(Tournament.objects.exclude(status__in=["draft", "cancelled"]).order_by()
                .values("game_id").annotate(pool=Sum("prize_pool")).values_list("game_id", "pool"))


def comparison(request, items, label, load_details=None):
    options = {item.slug: item for item in items}
    chosen = list(dict.fromkeys(k for k in request.GET.getlist("pick")[:2] if k in options))
    for key in options:
        if len(chosen) == 2:
            break
        if key not in chosen:
            chosen.append(key)
    picks = [options[key] for key in chosen]
    if load_details and picks:
        details = load_details([p.pk for p in picks])
        picks = [details[p.pk] for p in picks if p.pk in details]
    rows = []
    if len(picks) == 2:
        for (name, a), (_, b) in zip(picks[0].metrics, picks[1].metrics):
            rows.append((name, a, b, max(a, b, 1)))
    return {"title": "Compare " + label.lower(), "label": label, "options": items,
            "picks": picks, "rows": rows}


def overview(user, game, profile, positions, events):
    from apps.teams.models import TournamentRoster
    from apps.tournaments.services import eligibility

    played = TournamentRoster.objects.filter(entry__status="accepted", entry__tournament__game=game,
        entry__tournament__status__in=["ongoing", "completed"])
    titles = played.filter(entry__tournament__status="completed",
                           entry__tournament__winner_id=F("entry__team_id"))
    from apps.teams.models import PlayerCard
    stars = PlayerCard.objects.filter(public=True, user__is_active=True,
        user__appearances__in=titles).select_related("user__profile").annotate(
            total=Count("user__appearances__entry__tournament", distinct=True)
        ).order_by("-total", "user__username")[:3]
    info = {"stars": stars}
    if not user.is_authenticated:
        return info
    squads = list(user.teams.filter(game=game).select_related("game", "game_mode"))
    info.update(my_teams=squads, appearances=played.filter(player=user).count(),
                titles=titles.filter(player=user).count())
    if profile:
        suggestions = []
        for team in positions.exclude(pk__in=[s.pk for s in squads]):
            if profile.preferred_mode_id and profile.preferred_mode.team_size != team.capacity:
                continue
            team.score, team.reasons = compatibility(profile, team)
            if team.score:
                suggestions.append(team)
        info["fits"] = sorted(suggestions, key=lambda t: -t.score)[:3]
    now = timezone.now()
    if squads:
        for event in events.filter(status="open", registration_start__lte=now, registration_end__gt=now):
            for team in squads:
                if team.captain_id == user.pk and team.capacity == event.capacity and all(ok for _, ok in eligibility(event, team)):
                    return dict(info, eligible=event, eligible_team=team)
    return info
