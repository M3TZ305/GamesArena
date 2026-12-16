from django.core.paginator import Paginator
from django.db.models import Q

from apps.games.models import Game
from apps.moderation.models import TeamBan, UserBan
from apps.teams.models import PlayerCard, Team
from apps.tournaments.models import Tournament

SEARCH_CATEGORIES = [
    ("games", "Games", "bi-controller"),
    ("tournaments", "Tournaments", "bi-trophy"),
    ("teams", "Teams", "bi-people"),
    ("players", "Players", "bi-person"),
]


def get_search_querysets(query):
    games = (
        Game.objects.filter(is_active=True)
        .filter(
            Q(name__icontains=query)
            | Q(description__icontains=query)
        )
        .order_by("name")
    )

    tournaments = (
        Tournament.objects.filter(
            is_suspended=False,
            status__in=[
                Tournament.Status.OPEN,
                Tournament.Status.CLOSED,
                Tournament.Status.ONGOING,
                Tournament.Status.COMPLETED,
            ],
        )
        .filter(
            Q(game__is_active=True)
            | Q(status=Tournament.Status.COMPLETED)
        )
        .filter(
            Q(title__icontains=query)
            | Q(description__icontains=query)
            | Q(game__name__icontains=query)
        )
        .select_related("game", "game_mode")
        .order_by("-start_date", "title")
    )

    teams = (
        Team.objects.filter(game__is_active=True)
        .exclude(
            pk__in=TeamBan.objects.active().values("team_id")
        )
        .filter(
            Q(name__icontains=query)
            | Q(tag__icontains=query)
            | Q(description__icontains=query)
            | Q(game__name__icontains=query)
        )
        .select_related("game")
        .order_by("name")
    )

    # Search only publicly published player cards.
    players = (
        PlayerCard.objects.filter(
            public=True,
            user__is_active=True,
        )
        .exclude(
            user_id__in=UserBan.objects.active().values("user_id")
        )
        .filter(
            Q(user__username__icontains=query)
            | Q(user__profile__gaming_name__icontains=query)
        )
        .select_related("user", "user__profile")
        .order_by("user__username")
    )

    return {
        "games": games,
        "tournaments": tournaments,
        "teams": teams,
        "players": players,
    }


def get_search_context(query, category="all", page_number=1):
    query = query.strip()[:100]

    allowed_categories = {
        "all",
        *(key for key, _, _ in SEARCH_CATEGORIES),
    }

    if category not in allowed_categories:
        category = "all"

    context = {
        "query": query,
        "category": category,
        "tabs": [],
        "groups": [],
        "result_count": 0,
        "page_obj": None,
        "valid_query": len(query) >= 2,
    }

    if not context["valid_query"]:
        return context

    querysets = get_search_querysets(query)

    counts = {
        key: queryset.count()
        for key, queryset in querysets.items()
    }

    total = sum(counts.values())

    context["tabs"] = [
        {
            "key": "all",
            "label": "All",
            "count": total,
        }
    ]

    for key, label, icon in SEARCH_CATEGORIES:
        context["tabs"].append({
            "key": key,
            "label": label,
            "count": counts[key],
        })

        if not counts[key]:
            continue

        if category == "all":
            items = querysets[key][:4]

        elif category == key:
            paginator = Paginator(querysets[key], 12)
            page_obj = paginator.get_page(page_number)

            items = page_obj.object_list
            context["page_obj"] = page_obj

        else:
            continue

        context["groups"].append({
            "key": key,
            "label": label,
            "icon": icon,
            "count": counts[key],
            "items": items,
        })

    context["result_count"] = (
        total if category == "all" else counts[category]
    )

    return context