from datetime import timedelta

from django.db.models import Sum, Count, Exists, OuterRef, Q, F
from django.db.models.functions import Coalesce, TruncDate
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import OrganizerApplication
from apps.games.models import Game
from apps.teams.models import Team
from apps.tournaments.models import Tournament, Contest, TournamentRegistration as Entry
from ..models import Report, AuditLog
from .statistics import account_summary, get_user_growth, past_end_date


def link(section, status=""):
    url = reverse("dashboard:management_list", args=[section])
    return url + ("?status=" + status if status else "")


def disputes():
    return Contest.objects.filter(reviewer=None, tournament__status="ongoing",
                                  tournament__is_suspended=False).exclude(dispute="")


def events(qs):
    incomplete = Entry.objects.filter(tournament_id=OuterRef("pk"), status="accepted").annotate(
        players=Count("lineup"),
        required=Coalesce("tournament__game_mode__team_size", "tournament__game__team_size")
    ).exclude(players=F("required"))
    return qs.select_related("game", "game_mode", "organizer").annotate(
        filled=Count("registrations", filter=Q(registrations__status="accepted")),
        waiting=Count("registrations", filter=Q(registrations__status="pending")),
        unchecked=Count("registrations", filter=Q(registrations__status="accepted", registrations__checked_in_at=None)),
        missing=Exists(incomplete),
        disputed=Exists(disputes().filter(tournament_id=OuterRef("pk"))),
    )


def readiness():
    return events(Tournament.objects.filter(
        status__in=["open", "closed"], is_suspended=False,
        start_date__lte=timezone.now() + timedelta(days=2),
    )).filter(
        Q(filled__lt=F("max_teams")) | Q(missing=True) | Q(game__is_active=False)
        | Q(rules="") | Q(check_in_start__isnull=False, unchecked__gt=0)
    )


def health(event):
    if event.is_suspended:
        return "Suspended"
    if event.status in {"cancelled", "completed", "draft"}:
        return event.get_status_display()
    if event.disputed:
        return "Disputed result"
    if event.end_date and event.end_date < timezone.now():
        return "Past end date"
    if event.missing:
        return "Incomplete lineup"
    if event.status == "ongoing":
        return "Live"
    if event.waiting:
        return "Review entries"
    if not event.rules or not event.game.is_active:
        return "Check event details"
    if event.filled < event.max_teams:
        return "Needs teams"
    if event.check_in_start and event.unchecked:
        return "Awaiting check-in"
    return "Ready" if event.status == "closed" else "Close registration"


def prepare(qs):
    rows = list(events(qs))
    for row in rows:
        row.health = health(row)
    return rows


def metric(name, value, icon, url, note="", tone="mint"):
    return dict(name=name, value=value, icon=icon, url=url, note=note, tone=tone)


def readable_log(rows):
    for row in rows:
        row.label = row.action.replace("_", " ").capitalize()
    return rows


def event_summary(events):
    return events.aggregate(
        total=Count("pk"),
        hosts=Count("organizer_id", distinct=True),
        overdue=Count("pk", filter=past_end_date()),
        completed=Count("pk", filter=Q(status="completed")),
        cancelled=Count("pk", filter=Q(status="cancelled")),
        pool=Sum("prize_pool", filter=~Q(status__in=["draft", "cancelled"]), default=0),
    )


def overview(user):
    cards, tasks = [], []
    can = user.has_perm
    data = {"cards": cards, "tasks": tasks}
    if can("accounts.view_user"):
        counts = account_summary()
        data["accounts"] = counts
        cards.append(metric("Total users", counts["total"], "people", link("users"),
                            f'{counts["enabled"]} enabled accounts'))
    if can("games.view_game"):
        data["library"] = Game.objects.aggregate(
            total=Count("pk"), active=Count("pk", filter=Q(is_active=True)),
        )
    if can("teams.view_team"):
        cards.append(metric("Teams", Team.objects.count(), "shield", link("teams"), "All registered teams", "blue"))
    if can("tournaments.view_tournament"):
        data["portfolio"] = event_summary(Tournament.objects.all())
        if count := data["portfolio"]["overdue"]:
            tasks.append(metric("Past scheduled end", count, "clock-history", link("tournaments", "overdue")))
        live = Tournament.objects.filter(status="ongoing", is_suspended=False)
        cards.append(metric("Live tournaments", live.count(), "broadcast", link("tournaments", "ongoing"),
                            "Excludes suspended events", "green"))
        data["live"] = prepare(live.order_by("start_date")[:4])
        short = readiness().order_by("start_date")
        data["short"] = list(short[:5])
        for event in data["short"]:
            event.health = health(event)
        if count := short.count():
            tasks.append(metric("Tournament readiness", count, "exclamation-triangle", link("tournaments", "readiness")))
    sources = [
        ("tournaments.view_contest", "matches", "disputed", "Disputed results", "flag",
         Contest.objects.filter(reviewer=None).exclude(dispute="")),
        ("dashboard.view_report", "reports", "escalated", "Escalated reports", "arrow-up-circle", Report.objects.filter(status="escalated")),
        ("dashboard.view_report", "reports", "open", "Open reports", "shield-exclamation", Report.objects.filter(status="open")),
        ("accounts.view_organizerapplication", "applications", "pending", "Organizer requests", "person-check",
         OrganizerApplication.objects.filter(status="pending")),
        ("tournaments.view_tournamentregistration", "entries", "pending", "Pending registrations", "clipboard-check",
         Entry.objects.filter(status="pending")),
    ]
    for permission, section, status, label, icon, qs in sources:
        if can(permission) and (count := qs.count()):
            tasks.append(metric(label, count, icon, link(section, status)))
    cards.append(metric("Pending items", sum(t["value"] for t in tasks), "inbox", "#attention", "Review queue", "gold"))
    if can("dashboard.view_auditlog"):
        data["activity"] = readable_log(AuditLog.objects.all()[:5])
    return data


def analytics(request):
    period = request.GET.get("days", "7")
    days = int(period) if period in {"7", "30", "90"} else 7
    today = timezone.localdate()
    start = today - timedelta(days=days-1)
    previous = start - timedelta(days=days)
    daily = Entry.objects.filter(registered_at__date__range=(previous, today)).annotate(
        day=TruncDate("registered_at")).values("day").annotate(n=Count("pk")).order_by()
    counts = {row["day"]: row["n"] for row in daily}
    step = {7: 1, 30: 5, 90: 15}[days]
    bars = []
    for offset in range(0, days, step):
        date = start + timedelta(days=offset)
        bars.append({"day": date, "total": sum(counts.get(date+timedelta(days=i), 0) for i in range(step))})
    peak = max(b["total"] for b in bars) or 1
    for b in bars:
        b["height"] = round(b["total"] / peak * 100)
    total = sum(b["total"] for b in bars)
    before = sum(n for day, n in counts.items() if day < start)
    change = f"{(total-before)/before:+.0%}" if before else ("First entries" if total else "No change")
    data = dict(periods=(7, 30, 90), days=days, step=step, bars=bars, total=total, previous=before, change=change)
    if request.resolver_match.url_name == "analytics":
        qs = Entry.objects.filter(registered_at__date__range=(start, today))
        top = list(qs.values("tournament__game__name").annotate(n=Count("pk")).order_by("-n", "tournament__game__name")[:5])
        for row in top:
            row["width"] = round(row["n"] / top[0]["n"] * 100)
        data["top"] = top
        accepted = qs.filter(status="accepted")
        roster = accepted.aggregate(
            slots=Sum(Coalesce("tournament__game_mode__team_size", "tournament__game__team_size"))
        )["slots"] or 0
        filled = accepted.aggregate(n=Count("lineup"))["n"]
        data["roster"] = f"{filled/roster:.0%}" if roster else "—"
        data["slots"] = roster
        data["filled"] = filled
        if request.user.has_perm("tournaments.view_tournament"):
            data["completed"] = Tournament.objects.filter(
                status="completed", end_date__date__range=(start, today)
            ).count()
        data["cards"] = [
            metric("Team entries", total, "clipboard-check", "#trend", f"{before} in prior period"),
            metric("Teams entered", qs.values("team_id").distinct().count(), "people", "#trend", "Unique teams", "blue"),
            metric("Accepted", qs.filter(status="accepted").count(), "check-circle", "#trend", "From these entries", "green"),
            metric("Games entered", qs.values("tournament__game_id").distinct().count(), "controller", "#ranking", "With registrations", "gold"),
        ]
        if request.user.has_perm("accounts.view_user"):
            daily_signups = get_user_growth(days)
            data["new_accounts"] = sum(day["total"] for day in daily_signups)
            data["accounts"] = account_summary()
            signup_bars = [
                {"day": daily_signups[i]["date"], "total": sum(d["total"] for d in daily_signups[i:i+step])}
                for i in range(0, days, step)
            ]
            peak = max(b["total"] for b in signup_bars) or 1
            for bar in signup_bars:
                bar["height"] = round(bar["total"] / peak * 100)
            data["signup_bars"] = signup_bars
        if request.user.has_perm("dashboard.view_auditlog"):
            data["activity"] = readable_log(AuditLog.objects.all()[:5])
    return data
