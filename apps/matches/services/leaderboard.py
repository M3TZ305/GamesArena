from collections import defaultdict
from datetime import timedelta

from django.utils import timezone
from django.db.models.functions import Coalesce
from apps.tournaments.models import TournamentRegistration

from django.core.paginator import Paginator
from django.db.models import Q

from apps.games.models import Game
from apps.moderation.models import TeamBan, UserBan
from apps.teams.models import PlayerCard, Team

PERIODS = (
    ("all", "All Time"),
    ("weekly", "Weekly"),
    ("monthly", "Monthly"),
)


def get_public_entries(category, game=None, query=""):
    if category == "teams":
        entries = (
            Team.objects.filter(game__is_active=True)
            .exclude(
                pk__in=TeamBan.objects.active().values("team_id")
            )
            .select_related("game")
            .order_by("name")
        )

        if game:
            entries = entries.filter(game=game)

        if query:
            entries = entries.filter(
                Q(name__icontains=query)
                | Q(tag__icontains=query)
            )

        return entries

    entries = (
        PlayerCard.objects.filter(
            public=True,
            user__is_active=True,
            user__is_superuser=False,
        )
        .exclude(user__groups__name="Administrator")
        .exclude(
            user_id__in=UserBan.objects.active().values("user_id")
        )
        .select_related("user", "user__profile")
        .order_by("user__username")
    )

    if game:
        entries = entries.filter(
            Q(user__game_profiles__game=game)
            | Q(user__appearances__entry__tournament__game=game)
        ).distinct()

    if query:
        player_query = query.removeprefix("@")

        if player_query:
            entries = entries.filter(
                Q(user__username__icontains=player_query)
                | Q(user__profile__gaming_name__icontains=player_query)
            )

    return entries


def get_ranked_entries(category, game=None, period="all", query=""):
    """Rank approved tournament entries, crediting the lineup at registration."""
    teams = category == "teams"
    public = get_public_entries(category, game)
    by_id = {(item.pk if teams else item.user_id): item for item in public}
    results = TournamentRegistration.objects.filter(
        status="accepted", tournament__status="completed",
        tournament__winner__isnull=False, tournament__game__is_active=True,
        tournament__is_suspended=False,
    ).annotate(finished=Coalesce("tournament__end_date", "tournament__start_date"))
    if game:
        results = results.filter(tournament__game=game)
    now = timezone.now()
    window = {"weekly": 7, "monthly": 30}.get(period)
    previous = now - timedelta(days=window or 7)
    if window:
        results = results.filter(finished__gt=previous - timedelta(days=window))
    key = "team_id" if teams else "lineup__player_id"
    current, past = defaultdict(list), defaultdict(list)
    for pk, team, champion, place, finished in results.values_list(
        key, "team_id", "tournament__winner_id", "placement", "finished"
    ):
        if pk not in by_id:
            continue
        award = 100 if team == champion else {2: 60, 3: 30}.get(place, 10)
        if not window or finished > previous:
            current[pk].append(award)
        if finished <= previous:
            past[pk].append(award)

    def order(scores):
        return sorted(scores, key=lambda pk: (
            -sum(scores[pk]), -scores[pk].count(100), len(scores[pk]), pk
        ))

    old_ranks = {pk: i for i, pk in enumerate(order(past), 1)}
    allowed = None
    if query:
        allowed = set(get_public_entries(category, game, query).values_list(
            "pk" if teams else "user_id", flat=True))
    rows = []
    for rank, pk in enumerate(order(current), 1):
        if allowed is not None and pk not in allowed:
            continue
        played = len(current[pk])
        wins = current[pk].count(100)
        rows.append({
            "entry": by_id[pk], "rank": rank, "played": played, "wins": wins,
            "losses": played - wins, "win_rate": round(100 * wins / played, 1),
            "points": sum(current[pk]),
            "change": old_ranks[pk] - rank if pk in old_ranks else None,
        })
    return rows


def get_leaderboard_context(
    category="players",
    game_slug="",
    period="all",
    query="",
    page_number=1,
):
    if category not in {"players", "teams"}:
        category = "players"

    if period not in dict(PERIODS):
        period = "all"

    query = query.strip()[:80]

    games = list(
        Game.objects.filter(is_active=True).order_by("name")
    )

    game = next(
        (item for item in games if item.slug == game_slug),
        None,
    )

    ranked_entries = get_ranked_entries(
        category=category,
        game=game,
        period=period,
        query=query,
    )

    page_obj = Paginator(ranked_entries, 15).get_page(page_number)
    rows = list(page_obj.object_list)
    podium = ranked_entries[:3] if not query and page_obj.number == 1 else []

    return {
        "category": category,
        "games": games,
        "selected_game": game,
        "period": period,
        "periods": PERIODS,
        "query": query,
        "rows": rows,
        "podium": podium,
        "page_obj": page_obj,
    }


def get_homepage_leaderboard():
    sections = []

    for category, title in (
        ("players", "Top Players"),
        ("teams", "Top Teams"),
    ):
        entries = get_ranked_entries(
            category=category,
            period="all",
        )

        if not entries:
            continue
        sections.append({
            "category": category,
            "title": title,
            "rows": entries[:5],
        })

    return sections