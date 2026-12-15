from collections import defaultdict
from datetime import date, timedelta

from django.db.models import Q
from django.shortcuts import get_object_or_404, render
from django.utils import timezone

from apps.games.models import Game
from apps.teams.models import Friendly, Team
from .models import Tournament


def calendar(request):
    today = timezone.localdate()
    try:
        focus = date.fromisoformat(request.GET.get("date", ""))
        if not 1901 <= focus.year <= 2099:
            focus = today
    except ValueError:
        focus = today
    weekly = request.GET.get("view") == "week"
    first = focus if weekly else focus.replace(day=1)
    start = first - timedelta(days=(first.weekday()+1) % 7)
    forward = start + timedelta(days=7) if weekly else (first + timedelta(days=32)).replace(day=1)
    previous = start - timedelta(days=7) if weekly else first - timedelta(days=1)
    end = forward if weekly else forward + timedelta(days=(6-forward.weekday()) % 7)
    days = defaultdict(list)
    entries = Tournament.objects.exclude(status__in=["cancelled", "draft"]).filter(
        start_date__date__gte=start, start_date__date__lt=end).select_related("game")
    team = game = None
    if slug := request.GET.get("team"):
        team = get_object_or_404(Team, slug=slug)
        entries = entries.filter(registrations__team=team, registrations__status="accepted")
        slots = list(team.schedule.all())
        if request.user.is_authenticated and team.members.filter(pk=request.user.pk).exists():
            for row in Friendly.objects.filter(Q(host=team) | Q(guest=team), status="accepted",
                    starts__date__gte=start, starts__date__lt=end).select_related("host", "guest"):
                rival = row.guest if team == row.host else row.host
                days[timezone.localdate(row.starts)].append((f"vs {rival}", row.starts,
                                                          team.get_absolute_url()+"?tab=friendlies"))
    elif slug := request.GET.get("game"):
        game = get_object_or_404(Game, slug=slug)
        entries = entries.filter(game=game)
    for event in entries:
        days[timezone.localdate(event.start_date)].append((event.title, event.start_date, event.get_absolute_url()))
    grid = []
    for offset in range((end-start).days):
        day = start + timedelta(days=offset)
        if team:
            for slot in slots:
                if slot.day == slot.DAYS[(day.weekday()+1) % 7][0]:
                    days[day].append(("Practice · " + slot.window, None, team.get_absolute_url()))
        grid.append((day, days[day]))
    return render(request, "tournaments/calendar.html", {
        "title": "Calendar", "grid": grid, "previous": previous, "forward": forward, "focus": focus,
        "weekly": weekly, "today": today, "game": game, "team": team,
    })
