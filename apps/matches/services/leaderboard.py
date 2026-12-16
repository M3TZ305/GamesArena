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
    # Connect the ranking service here once it is ready.
    return None


def get_unranked_row(entry):
    return {
        "entry": entry,
        "rank": None,
        "played": None,
        "wins": None,
        "losses": None,
        "win_rate": None,
        "points": None,
    }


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

    rankings_ready = ranked_entries is not None

    if rankings_ready:
        entries = ranked_entries
    else:
        period = "all"

        entries = get_public_entries(
            category=category,
            game=game,
            query=query,
        )

    paginator = Paginator(entries, 15)
    page_obj = paginator.get_page(page_number)

    if rankings_ready:
        rows = list(page_obj.object_list)
    else:
        rows = [
            get_unranked_row(entry)
            for entry in page_obj.object_list
        ]

    podium = []

    if rankings_ready and not query and page_obj.number == 1:
        podium = list(ranked_entries[:3])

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
        "rankings_ready": rankings_ready,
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

        sections.append({
            "category": category,
            "title": title,
            "ready": entries is not None,
            "rows": list(entries[:3]) if entries is not None else [],
        })

    return sections