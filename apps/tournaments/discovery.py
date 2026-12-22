from datetime import timedelta

from django.core.paginator import Paginator
from django.db.models.functions import Coalesce
from django.db.models import Case, Count, Exists, F, OuterRef, Q, Subquery, When
from django.shortcuts import render
from django.utils import timezone

from apps.games.models import Game
from apps.main.services.homepage import get_hero_tournaments
from . import services
from .models import Tournament, TournamentRegistration


def discover(request, queryset):
    user, params = request.user, request.GET
    now = timezone.now()
    host = user.has_perm("tournaments.add_tournament")
    entries = TournamentRegistration.objects.filter(
        team__members__pk=user.pk, status__in=["pending", "accepted", "waitlist"],
        tournament__status__in=["open", "closed", "ongoing"],
    )
    events = queryset.select_related("winner").annotate(
        filled=Count("registrations", filter=Q(registrations__status="accepted")),
        waiting=Count("registrations", filter=Q(registrations__status="pending")),
        saved=Exists(user.saved_events.filter(tournament=OuterRef("pk"))) if user.is_authenticated
        else Exists(Tournament.objects.none()),
        entry_status=Subquery(entries.filter(tournament=OuterRef("pk")).values("status")[:1]),
        entered=Exists(entries.filter(tournament=OuterRef("pk"))),
    )
    hosting = events.filter(organizer_id=user.pk) if host else events.none()
    events = events.exclude(status="draft")
    open_now = Q(status="open", registration_start__lte=now, registration_end__gt=now, game__is_active=True)
    groups = {
        "": ("Discover", events),
        "open": ("Open", events.filter(open_now, filled__lt=F("max_teams"))),
        "upcoming": ("Upcoming", events.filter(status__in=["open", "closed"], start_date__gt=now)),
        "ongoing": ("Live", events.filter(status="ongoing")),
        "completed": ("Completed", events.filter(status="completed")),
    }
    if user.is_authenticated:
        groups["mine"] = ("My entries", events.filter(entered=True))
        groups["saved"] = ("Saved", events.filter(saved=True))
    if host:
        groups["hosting"] = ("Hosting", hosting)
    scope = params.get("scope", "")
    tabs = [(key, title, qs.count()) for key, (title, qs) in groups.items()]
    results = groups.get(scope, ("", events.none()))[1]
    term = params.get("q", "").strip()
    if term:
        results = results.filter(Q(title__icontains=term) | Q(game__name__icontains=term) |
                                 Q(organizer__username__icontains=term) |
                                 Q(organizer__player_card__public=True, organizer__profile__gaming_name__icontains=term))
    for key, field in [("game", "game__slug"), ("region", "region"), ("mode", "mode")]:
        if value := params.get(key):
            results = results.filter(**{field: value})
    if device := params.get("platform"):
        results = results.filter(Q(platform=device) | Q(platform="", game__platform=device))
    if params.get("size") in {str(i) for i in range(1, 13)}:
        results = results.annotate(roster_size=Coalesce('game_mode__team_size', 'game__team_size')).filter(roster_size=int(params['size']))
    if params.get("available"):
        results = results.filter(open_now, filled__lt=F("max_teams"))
    if params.get("prize") in ("1", "1000", "5000", "10000"):
        results = results.filter(prize_pool__gte=int(params["prize"]))
    if params.get("date") in ("1", "7", "30"):
        today = timezone.localdate()
        results = results.filter(start_date__date__gte=today,
                                 start_date__date__lt=today + timedelta(days=int(params["date"])))
    order = {"latest": "-created_at", "prize": "-prize_pool", "closing": "registration_end"}
    if not scope and params.get("sort") not in order:
        results = results.order_by(
            Case(When(status="ongoing", then=0), When(open_now, then=1),
                 When(status__in=["open", "closed"], then=2), When(status="completed", then=3), default=4),
            Case(When(status="completed", then="start_date")).desc(), "start_date", "pk")
    else:
        results = results.order_by(order.get(params.get("sort"), "-start_date" if scope == "completed" else "start_date"), "pk")
    teams = list(user.led_teams.annotate(size=Count("members")).select_related("game")) if user.is_authenticated else []
    if params.get("eligible"):
        ready = [t for t in teams if t.size == t.capacity]
        candidates = results.filter(open_now, filled__lt=F("max_teams"), game_id__in=[t.game_id for t in ready])
        results = [e for e in candidates if any(t.game_id == e.game_id and
                   all(ok for _, ok in services.eligibility(e, t)) for t in ready)]
    page = Paginator(results, 9).get_page(params.get("page"))
    slides, live_now, closing = [], [], []
    if not any(value for key, value in params.items() if key != "page"):
        live_now = events.filter(status="ongoing").order_by("-start_date")[:3]
        closing = groups["open"][1].order_by("registration_end")[:2]
        slides = list(get_hero_tournaments(events.annotate(filled_count=F("filled"))))
    for event in [*page.object_list, *slides]:
        event.mine = host and event.organizer_id == user.pk
        event.cta, event.cta_icon = "View details", "trophy"
        event.anchor = ""
        if event.mine:
            event.cta, event.cta_icon, event.anchor = "Manage tournament", "sliders", "#manage"
        elif event.status == "ongoing":
            event.anchor = "#bracket"
            event.cta, event.cta_icon = (
                ("View draw", "diagram-3") if event.season_key else ("View live scores", "broadcast")
            )
        elif event.status == "completed":
            event.cta, event.cta_icon, event.anchor = "View final standings", "bar-chart", "#bracket"
        elif event.entered:
            event.anchor = "#entry"
            event.cta, event.cta_icon = {
                "pending": ("Pending approval", "clock"),
                "waitlist": ("My waitlist spot", "list-ol"),
            }.get(event.entry_status, ("Check in", "check-circle") if event.checking_in else ("My entry", "ticket"))
        elif event.accepting:
            own = [t for t in teams if t.game_id == event.game_id and t.capacity == event.capacity]
            event.anchor = "#entry"
            if not user.is_authenticated:
                event.cta, event.cta_icon = "Sign in to register", "box-arrow-in-right"
            elif not own:
                event.cta, event.cta_icon, event.anchor = "Find a team", "search", "#players"
            elif not any(t.size == event.capacity for t in own):
                event.cta, event.cta_icon, event.anchor = "Complete roster", "people", "#players"
            elif event.filled >= event.max_teams:
                event.cta, event.cta_icon = "Join waitlist", "hourglass-split"
            else:
                event.cta, event.cta_icon = "Register team", "person-plus"
    stats = None
    if scope == "hosting" and host:
        stats = [("Tournaments", hosting.count()), ("Confirmed teams", hosting.filter(
            registrations__status="accepted").values("registrations").distinct().count()),
            ("Awaiting review", TournamentRegistration.objects.filter(tournament__organizer=user,
             tournament__status__in=["open", "closed"], status="pending").count()),
            ("Live now", hosting.filter(status="ongoing").count())]
    filters = [
        ("game", "All games", Game.objects.filter(is_active=True).values_list("slug", "name")),
        ("platform", "Platform", Tournament.PLATFORMS),
        ("size", "Team size", [(str(n), f"{n}v{n}") for n in queryset.annotate(cap=Coalesce("game_mode__team_size", "game__team_size")).order_by("cap").values_list("cap", flat=True).distinct()]),
        ("prize", "Prize pool", [(str(n), f"{n:,}+ SAR") for n in (1, 1000, 5000, 10000)]),
        ("region", "Region", Tournament.REGIONS), ("mode", "Format", Tournament._meta.get_field("mode").choices),
        ("date", "Start date", [("1", "Today"), ("7", "Next 7 days"), ("30", "Next 30 days")]),
        ("sort", "Soonest", [("latest", "Newest"), ("prize", "Highest prize"), ("closing", "Closing first")]),
    ]
    return render(request, "tournaments/list.html", {
        "page": page, "tabs": tabs, "scope": scope, "slides": slides, "live_now": live_now, "closing": closing, "stats": stats,
        "filters": [(name, label, choices, params.get(name)) for name, label, choices in filters],
    })
