from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q
from django.http import HttpResponse
import csv
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from .discovery import discover
from apps.games.models import Game
from . import services
from .forms import TournamentForm
from .models import Tournament, TournamentRegistration


def visible(user):
    events = Tournament.objects.select_related("game", "game_mode", "organizer", "organizer__profile")
    if user.has_perm("tournaments.add_tournament"):
        return events.filter(~Q(status="draft") | Q(organizer_id=user.pk))
    return events.exclude(status="draft")


@login_required
@permission_required("tournaments.add_tournament", raise_exception=True)
def dashboard(request):
    return redirect(reverse("tournaments:list", query={"scope": "hosting"}))


def catalog(request):
    return discover(request, visible(request.user))


@login_required
@permission_required("tournaments.add_tournament", raise_exception=True)
def export(request, slug):
    event = get_object_or_404(Tournament, slug=slug, organizer=request.user)
    response = HttpResponse(content_type="text/csv; charset=utf-8")
    response["Content-Disposition"] = f'attachment; filename="{event.slug}-teams.csv"'
    response.write("\ufeff")
    writer = csv.writer(response)
    writer.writerow(["Team", "Captain", "Players", "Status", "Checked in"])
    for row in event.registrations.select_related("team__captain").prefetch_related("team__members"):
        cells = [row.team.name, row.team.captain.username, ", ".join(m.username for m in row.team.members.all()),
                 row.get_status_display(), "Yes" if row.checked_in_at else "No"]
        writer.writerow(["'" + c if c.lstrip().startswith(("=", "+", "-", "@")) else c for c in cells])
    return response


def detail(request, slug):
    event = get_object_or_404(visible(request.user), slug=slug)
    owner = event.organizer_id == request.user.pk and request.user.has_perm("tournaments.add_tournament")
    entries = event.registrations.select_related("team")
    options = []
    now = timezone.now()
    offers = services.offers(event)
    queue = [r.team_id for r in entries.filter(status="waitlist").order_by("registered_at", "pk")
             if r.team_id not in offers or offers[r.team_id]]
    roster = event.recruiting.annotate(size=Count("members")).filter(
        size__lt=F("game__team_size"), is_recruiting=True)
    personal = entries.filter(team__members__pk=request.user.pk).exclude(status="withdrawn") if request.user.is_authenticated else []
    if request.user.is_authenticated and event.status in {"open", "closed"}:
        for team in request.user.led_teams.filter(game=event.game).select_related('game_mode', 'game'):
            if team.capacity != event.capacity:
                continue
            entry = entries.filter(team=team).exclude(status="withdrawn").first()
            checks = [] if entry else services.eligibility(event, team)
            options.append({
                "team": team, "entry": entry, "checks": checks,
                "ready": all(ok for _, ok in checks),
                "can_wait": event.accepting and entries.filter(status="accepted").count() >= event.max_teams
                            and all(ok or label == "Available slot" for label, ok in checks),
                "score": round(100 * sum(ok for _, ok in checks) / len(checks)) if checks else 100,
                "conflicts": services.clashes(event, team) if not entry else [],
                "position": queue.index(team.pk) + 1 if team.pk in queue else 0,
                "offer": offers.get(team.pk), "listed": team in roster,
                "short": team.members.count() < event.capacity,
            })
    event.saved = request.user.is_authenticated and event.bookmarks.filter(user=request.user).exists()
    return render(request, "tournaments/detail.html", {
        "event": event, "game": event.game, "owner": owner, "options": options, "personal": personal,
        "confirmed": entries.filter(status="accepted"), "recruiting": roster,
        "pending": entries.filter(status="pending") if owner and event.status in ("open", "closed") else [],
        "checklist": services.checklist(event) if owner else [],
        "can_release": event.check_in_end and event.check_in_end <= now < event.start_date,
        "queue_size": len(queue), "now": now,
    })


@login_required
@permission_required("tournaments.add_tournament", raise_exception=True)
@transaction.atomic
def edit(request, slug=None):
    event = get_object_or_404(Tournament.objects.select_for_update(), slug=slug, organizer=request.user,
                              status__in=["draft", "open", "closed"]) if slug else None
    game = Game.objects.filter(slug=request.GET.get("game"), is_active=True).first()
    form = TournamentForm(request.POST if request.method == "POST" else None, request.FILES or None,
                          instance=event, initial={} if event else {"game": game})
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.organizer = request.user
        if request.POST.get("publish") and obj.status == "draft":
            obj.status = "open"
        obj.save()
        form.save_prizes(obj)
        messages.success(request, "Draft saved." if obj.status == "draft" else "Tournament saved.")
        return redirect(obj)
    steps = [
        ("Basics", ["title", "game", "game_mode", "banner", "description", "region", "platform"]),
        ("Competition", ["max_teams", "mode", "venue", "rules"]),
        ("Schedule & prizes", ["registration_start", "registration_end", "start_date", "end_date",
                               "check_in_start", "check_in_end", "prize_pool", "first", "second", "third"]),
    ]
    return render(request, "tournaments/editor.html", {
        "steps": [(label, [form[key] for key in keys]) for label, keys in steps],
        "form": form, "event": event, "title": "Edit tournament" if event else "Create tournament",
    })


@login_required
@require_POST
def action(request, slug):
    event = get_object_or_404(visible(request.user), slug=slug)
    try:
        result = services.act(event.pk, request.user, request.POST)
    except ValidationError as error:
        messages.error(request, error.messages[0])
    except (ValueError, OverflowError, IntegrityError, Tournament.DoesNotExist):
        messages.error(request, "Entry unavailable. Refresh and try again.")
    else:
        messages.success(request, result)
    if request.POST.get("source") == "directory":
        return redirect(reverse("tournaments:list", query=request.GET))
    target = request.POST.get("panel", "entry")
    if target not in ("manage", "announcements", "entry", "players", "overview"):
        target = "overview"
    return redirect(event.get_absolute_url() + "#" + target)


@login_required
def delete(request, slug):
    event = get_object_or_404(visible(request.user), slug=slug, organizer=request.user, status="draft")
    if request.method == "POST":
        event.delete()
        messages.success(request, "Draft deleted.")
        return redirect("tournaments:list")
    return render(request, "arena/delete.html", {"object": event})
