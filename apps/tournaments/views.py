from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Count, F, Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from apps.arena import directory, editor
from apps.games.models import Game
from . import services
from .forms import TournamentForm
from .models import Tournament


def visible(user):
    events = Tournament.objects.select_related("game", "organizer")
    return events.filter(~Q(status="draft") | Q(organizer_id=user.pk))


def catalog(request):
    events = visible(request.user).annotate(
        filled=Count("registrations", filter=Q(registrations__status="accepted")))
    if game := request.GET.get("game"):
        events = events.filter(game__slug=game)
    scope = request.GET.get("scope")
    if scope == "mine":
        events = events.filter(organizer_id=request.user.pk)
    elif scope == "open":
        now = timezone.now()
        events = events.filter(status="open", registration_start__lte=now, registration_end__gt=now,
                               game__is_active=True, filled__lt=F("max_teams"))
    elif scope in {"ongoing", "completed"}:
        events = events.filter(status=scope)
    return directory(request, events.filter(title__icontains=request.GET.get("q", "").strip()).order_by("start_date", "pk"),
                     games=Game.objects.filter(is_active=True))


def detail(request, slug):
    event = get_object_or_404(visible(request.user), slug=slug)
    owner = event.organizer_id == request.user.pk
    entries = event.registrations.select_related("team")
    options = []
    if request.user.is_authenticated and event.status in {"open", "closed"}:
        for team in request.user.led_teams.filter(game=event.game):
            entry = entries.filter(team=team).exclude(status="withdrawn").first()
            checks = [] if entry else services.eligibility(event, team)
            options.append((team, entry, checks, all(ok for _, ok in checks)))
    return render(request, "tournaments/detail.html", {
        "event": event, "game": event.game, "owner": owner, "options": options,
        "participants": services.participants(event), "pending": entries.filter(status="pending") if owner else [],
    })


@login_required
@permission_required("tournaments.add_tournament", raise_exception=True)
@transaction.atomic
def edit(request, slug=None):
    event = get_object_or_404(Tournament.objects.select_for_update(), slug=slug, organizer=request.user,
                              status__in=["draft", "open", "closed"]) if slug else None
    game = Game.objects.filter(slug=request.GET.get("game"), is_active=True).first()
    form = TournamentForm(request.POST if request.method == "POST" else None, request.FILES,
                          instance=event, initial={} if event else {"game": game})
    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.organizer = request.user
        obj.save()
        messages.success(request, "Changes saved." if event else "Draft saved. Publish to open registration.")
        return redirect(obj)
    return editor(request, form, "Edit tournament" if event else "Create tournament",
                  "Save changes" if event else "Save draft", event or reverse("tournaments:list"))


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
    return redirect(event)


@login_required
def delete(request, slug):
    event = get_object_or_404(Tournament, slug=slug, organizer=request.user, status="draft")
    if request.method == "POST":
        event.delete()
        messages.success(request, "Draft deleted.")
        return redirect("tournaments:list")
    return render(request, "arena/delete.html", {"object": event})
