from collections import Counter, defaultdict
from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models import Count, F, Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from apps.games.models import Game
from apps.matches.models import ArchivedMatch
from apps.moderation.models import TeamBan, UserBan
from apps.teams.models import PlayerCard, Team
from apps.tournaments.competition import result_approved
from apps.tournaments.models import Contest, TournamentRegistration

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
        .exclude(user__groups__name__in=["Administrator", "Organizers", "Moderator"])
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


AWARDS = (
    ("wins", "Match wins", 10),
    ("titles", "Championships", 100),
    ("seconds", "Second place", 60),
    ("thirds", "Third place", 30),
    ("events", "Participations", 5),
)


def eligible_entries():
    return TournamentRegistration.objects.filter(
        Q(tournament__status="completed", tournament__winner__isnull=False)
        | Q(tournament__status="ongoing"),
        status="accepted", tournament__game__is_active=True, tournament__is_suspended=False,
    )


def outcomes(events, subject=None):
    """Real fixtures supersede the entire archived bracket, even while under review."""
    ids = events.values("tournament_id")
    fixtures = Contest.objects.filter(
        tournament_id__in=ids, left__status="accepted", right__status="accepted",
        left__tournament_id=F("tournament_id"), right__tournament_id=F("tournament_id"),
    ).order_by()
    archived = ArchivedMatch.objects.filter(
        tournament_id__in=ids, tournament__contests__isnull=True, tournament__status="completed",
        winner__status="accepted", loser__status="accepted",
        winner__tournament_id=F("tournament_id"), loser__tournament_id=F("tournament_id"),
        winner__placement__lt=F("loser__placement"),
    )
    # A removed registration or changed placement invalidates the whole archived draw.
    valid = archived.filter(
        Q(stage=4, winner__placement__lte=2, loser__placement__gte=3)
        | Q(stage=3, winner__placement=3, loser__placement=4)
        | Q(stage=2, winner__placement=1, loser__placement=2, winner__team_id=F("tournament__winner_id"))
    ).values("tournament_id").annotate(n=Count("pk")).filter(n=4)
    archived = archived.filter(tournament_id__in=valid.values("tournament_id"))
    if subject is not None:
        fixtures = fixtures.filter(Q(left_id__in=subject) | Q(right_id__in=subject)).select_related(
            "tournament__game", "tournament__game_mode", "left__team", "right__team")
        archived = archived.filter(Q(winner_id__in=subject) | Q(loser_id__in=subject)).select_related(
            "tournament__game", "tournament__game_mode", "winner__team", "loser__team")
    for match in fixtures:
        if result_approved(match):
            won, lost = match.left_id, match.right_id
            if match.left_score < match.right_score:
                won, lost = lost, won
            yield won, lost, match
    for match in archived:
        yield match.winner_id, match.loser_id, match


def match_counts(events):
    counts = defaultdict(Counter)
    for winner, loser, match in outcomes(events):
        counts[winner]["wins"] += 1
        counts[loser]["losses"] += 1
        if isinstance(match, ArchivedMatch):
            counts[winner]["archived"] += 1
            counts[loser]["archived"] += 1
    return counts


def points(stats):
    return sum(stats[key] * value for key, _, value in AWARDS)


def standings(scores):
    return sorted(scores, key=lambda pk: (
        -points(scores[pk]), -scores[pk]["titles"], -scores[pk]["wins"],
        scores[pk]["events"], pk,
    ))


def score_tables(teams, eligible, game=None, period="all", per_game=None):
    results = eligible_entries().annotate(finished=Coalesce("tournament__end_date", "tournament__start_date"))
    if game:
        results = results.filter(tournament__game=game)
    now = timezone.now()
    window = {"weekly": 7, "monthly": 30}.get(period)
    previous = now - timedelta(days=window or 7)
    if window:
        results = results.filter(Q(tournament__status="ongoing") | Q(finished__gt=previous - timedelta(days=window)))
    key = "team_id" if teams else "lineup__player_id"
    current, past = defaultdict(Counter), defaultdict(Counter)
    matches = match_counts(results)
    for entry, pk, team, champion, place, checked, status, start, finish, game_id in results.values_list(
        "pk", key, "team_id", "tournament__winner_id", "placement", "checked_in_at",
        "tournament__status", "tournament__start_date", "finished", "tournament__game_id",
    ):
        if pk not in eligible:
            continue
        stats = matches[entry].copy()
        completed = status == "completed"
        # Other formats need actual fixtures for match credit.
        if not stats and not (completed and (checked or place or team == champion)):
            continue
        stats["events"] = 1
        if completed:
            if team == champion:
                stats["titles"] = 1
            elif place == 2:
                stats["seconds"] = 1
            elif place == 3:
                stats["thirds"] = 1
        # Contests have no approval timestamp. Use the event date for both sides.
        when = finish if completed else start
        if not window or when > previous:
            current[pk].update(stats)
            if per_game is not None:
                per_game[game_id][pk].update(stats)
        if when <= previous and (not window or when > previous - timedelta(days=window)):
            past[pk].update(stats)

    return current, past


def totals(stats):
    wins, losses = stats["wins"], stats["losses"]
    played = wins + losses
    return {
        "played": played, "wins": wins, "losses": losses,
        "win_rate": round(100 * wins / played, 1) if played else None,
        "points": points(stats),
        "titles": stats["titles"], "archived": stats["archived"],
        "silver": stats["seconds"], "bronze": stats["thirds"], "events": stats["events"],
    }


def get_ranked_entries(category, game=None, period="all", query=""):
    """Credit the recorded tournament lineup, even after a player changes teams."""
    teams = category == "teams"
    public = get_public_entries(category, game)
    by_id = {(item.pk if teams else item.user_id): item for item in public}
    current, past = score_tables(teams, by_id, game, period)
    old_ranks = {pk: i for i, pk in enumerate(standings(past), 1)}
    allowed = None
    if query:
        allowed = set(get_public_entries(category, game, query).values_list(
            "pk" if teams else "user_id", flat=True))
    rows = []
    for rank, pk in enumerate(standings(current), 1):
        if allowed is not None and pk not in allowed:
            continue
        stats = current[pk]
        rows.append({
            "entry": by_id[pk], "rank": rank, **totals(stats),
            "breakdown": [(label, stats[key], value, stats[key] * value) for key, label, value in AWARDS],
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
        "awards": AWARDS,
        "query": query,
        "rows": rows,
        "has_matches": any(row["played"] for row in rows),
        "has_archive": any(row["archived"] for row in rows),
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