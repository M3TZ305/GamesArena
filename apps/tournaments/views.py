import csv

from django.contrib import messages
from django.contrib.auth.decorators import login_required, permission_required
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import Avg, Count, Prefetch, Q
from django.db.models.functions import Coalesce
from django.http import FileResponse, Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST, require_http_methods

from apps.dashboard.services.platform import get_support_email
from apps.games.models import Game
from apps.notifications.services.events import notify_tournament_participants
from apps.teams.models import Attendance, TournamentRoster

from . import services
from .discovery import discover
from .forms import TournamentForm
from .models import Contest, Tournament, TournamentRegistration, TournamentRating


@never_cache
@login_required
@require_GET
def evidence(request, pk):
    from apps.dashboard.permissions import get_dashboard_role

    match = get_object_or_404(
        Contest.objects.select_related("tournament", "left__team", "right__team"), pk=pk
    )
    user = request.user
    reviewer = get_dashboard_role(user) in {"administrator", "moderator"} and user.has_perm("tournaments.view_contest")
    organizer = match.tournament.organizer_id == user.pk and user.has_perm("tournaments.add_tournament")
    captain = user.pk in (match.left.team.captain_id, match.right.team.captain_id)
    if not match.proof or not (reviewer or organizer or captain):
        raise Http404
    try:
        return FileResponse(match.proof.open("rb"), as_attachment=True)
    except FileNotFoundError as exc:
        raise Http404 from exc


def visible(user):
    events = Tournament.objects.select_related("game", "game_mode", "organizer__player_card", "organizer__profile")
    if user.has_perm("tournaments.add_tournament"):
        return events.filter(~Q(status="draft") | Q(organizer_id=user.pk))
    return events.exclude(status="draft")


@login_required
@permission_required("tournaments.add_tournament", raise_exception=True)
def dashboard(request):
    from apps.dashboard.services.spaces import spaces
    if "organizer" in spaces(request):
        return redirect("dashboard:organizer")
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


@never_cache
def detail(request, slug):
    if slug.startswith("demo-series-"):
        original = visible(request.user).filter(season_key="legacy:"+slug).first()
        if original:
            return redirect(original)
    event = get_object_or_404(visible(request.user), slug=slug)
    owner = event.organizer_id == request.user.pk and request.user.has_perm("tournaments.add_tournament")
    entries = event.registrations.select_related("team")
    lineup = Prefetch("lineup", queryset=TournamentRoster.objects.select_related(
        "player__profile", "player__player_card").order_by("-captain", "pk"))
    options = []
    now = timezone.now()
    offers = services.offers(event)
    queue = [r.team_id for r in entries.filter(status="waitlist").order_by("registered_at", "pk")
             if r.team_id not in offers or offers[r.team_id]]
    roster = event.recruiting.annotate(size=Count("members")).filter(
        size__lt=Coalesce("game_mode__team_size", "game__team_size"), is_recruiting=True)
    personal = entries.filter(Q(lineup__player_id=request.user.pk) | Q(team__captain_id=request.user.pk)).distinct().exclude(status="withdrawn") if request.user.is_authenticated else []
    if (request.user.is_authenticated and event.status in {"open", "closed"}
            and not request.user.competition_staff and request.user.pk != event.organizer_id):
        for team in request.user.led_teams.filter(game=event.game).select_related('game_mode', 'game'):
            if not team.supports(event):
                continue
            entry = entries.filter(team=team).exclude(status="withdrawn").first()
            checks = [] if entry else services.eligibility(event, team)
            pool = list(services.candidates(event, team)) if not entry else []
            picking = len(pool) > event.capacity
            if not entry:
                checks = [(label, team.supports(event) if label == "Matching mode" else ok)
                          for label, ok in checks if not picking or label not in
                          ("No schedule conflict", "No player on another entry")]
            options.append({
                "pool": pool, "picking": picking,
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
    room = []
    analytics = []
    if owner:
        counts = dict(entries.order_by().values("status").annotate(n=Count("pk")).values_list("status", "n"))
        analytics = [(label, counts.get(key, 0)) for key, label in TournamentRegistration.Status.choices]
        analytics.append(("Checked in", entries.filter(status="accepted", checked_in_at__isnull=False).count()))
    if request.user.is_authenticated:
        room = entries.filter(status="accepted", lineup__player=request.user,
            team__members=request.user).prefetch_related(
                lineup, Prefetch("ready_checks__answers", queryset=Attendance.objects.select_related("player__profile", "player__player_card")))
        from apps.teams.readiness import attendance
        for row in room:
            row.tournament = event
            attendance(row, request.user)
    can_rate = event.status == "completed" and request.user.is_authenticated and entries.filter(
        lineup__player=request.user, status="accepted").exists()
    standings = []
    draw = []
    if event.status in ("completed", "ongoing", "closed"):
        from .results import award_totals, rounds
        rows = list(entries.filter(status="accepted").order_by("placement", "pk"))
        if event.status == "completed":
            standings = [entry for entry in rows if entry.placement]
            award_totals(standings)
        if event.season_key and not event.contests.exists():
            draw = rounds(event, rows, now)
    from .competition import board
    contests = board(event, request.user)
    steps = ["Registration", "Check-in", "Competition", "Podium"]
    current = {"completed": 3, "ongoing": 2, "closed": 1}.get(event.status, int(event.checking_in))
    event.saved = request.user.is_authenticated and event.bookmarks.filter(user=request.user).exists()
    pending = []
    if owner and event.status in ("open", "closed"):
        pending = list(entries.filter(status="pending").prefetch_related(lineup))
        for entry in pending:
            entry.self_review = entry.team.captain_id == request.user.pk or any(
                seat.player_id == request.user.pk for seat in entry.lineup.all()
            )
    return render(request, "tournaments/detail.html", {
        "event": event, "game": event.game, "owner": owner, "options": options, "personal": personal,
        "confirmed": entries.filter(status="accepted").prefetch_related(lineup), "recruiting": roster,
        "pending": pending,
        "checklist": services.checklist(event) if owner else [],
        "can_release": event.check_in_end and event.check_in_end <= now < event.start_date,
        "steps": steps, "current_step": steps[current], "contests": contests, "standings": standings, "draw": draw, "room": room, "analytics": analytics, "can_rate": can_rate,
        "my_rating": event.ratings.filter(player=request.user).first() if can_rate else None,
        "rating": event.ratings.aggregate(avg=Avg("score"), total=Count("pk")) if event.status == "completed" else None,
        "queue_size": len(queue), "now": now,
        "support_email": get_support_email(),
    })


@login_required
@permission_required("tournaments.add_tournament", raise_exception=True)
@transaction.atomic
def edit(request, slug=None):
    event = get_object_or_404(Tournament.objects.select_for_update(), slug=slug, organizer=request.user,
                              status__in=["draft", "open", "closed"]) if slug else None
    if event and event.is_suspended:
        messages.error(
            request,
            "This tournament has been suspended."
        )
        return redirect(event)

    game = Game.objects.filter(slug=request.GET.get("game"), is_active=True).first()
    previous_schedule = None
    if event and event.status != "draft":
        previous_schedule = (
            event.start_date,
            event.end_date,
            event.check_in_start,
            event.check_in_end,
        )
    form = TournamentForm(request.POST if request.method == "POST" else None, request.FILES or None,
                          instance=event, initial={} if event else {"game": game})
    if request.method == "POST" and "_validate_step" in request.POST:
        step_fields = {
            "basics": (
                "title",
                "game",
                "game_mode",
                "banner",
                "description",
                "region",
                "platform",
            ),
            "competition": (
                "max_teams",
                "mode",
                "venue",
                "rules",
            ),
            "schedule": (
                "registration_start",
                "registration_end",
                "check_in_start",
                "check_in_end",
                "start_date",
                "end_date",
            ),
            "prizes": (
                "entry_fee",
                "prize_pool",
                "first",
                "second",
                "third",
            ),
        }
        selected = step_fields.get(request.POST.get("_validate_step"))
        if selected is None:
            return JsonResponse({
                "valid": False,
                "errors": {"__all__": ["Invalid validation step."]},
            })

        form.is_valid()
        errors = {
            name: [str(error) for error in form.errors.get(name, [])]
            for name in selected
            if name in form.errors
        }
        non_field_errors = [
            str(error) for error in form.non_field_errors()
        ]
        if non_field_errors:
            errors["__all__"] = non_field_errors

        return JsonResponse({
            "valid": not errors,
            "errors": errors,
        })

    if request.method == "POST" and form.is_valid():
        obj = form.save(commit=False)
        obj.organizer = request.user
        if request.POST.get("publish") and obj.status == "draft":
            obj.status = "open"
        obj.save()
        form.save_prizes(obj)
        new_schedule = (
            obj.start_date,
            obj.end_date,
            obj.check_in_start,
            obj.check_in_end,
        )
        if (
            previous_schedule is not None
            and previous_schedule != new_schedule
        ):
            notify_tournament_participants(
                obj,
                "Tournament Schedule Updated",
                (
                    f"The competition or check-in schedule "
                    f"for {obj.title} has changed. "
                    "Please review the updated tournament details."
                ),
                statuses=("accepted", "pending", "waitlist"),
                exclude_user_id=request.user.pk,
            )
        messages.success(request, "Draft saved." if obj.status == "draft" else "Tournament saved.")
        return redirect(obj)
    def fields(*names):
        return [form[name] for name in names]

    steps = [
        {
            "key": "basics",
            "title": "Basics",
            "icon": "info-circle",
            "description": "Name the tournament and choose where it will run.",
            "fields": fields(
                "title",
                "game",
                "game_mode",
                "banner",
                "description",
                "region",
                "platform",
            ),
        },
        {
            "key": "competition",
            "title": "Competition",
            "icon": "people",
            "description": "Choose the format, capacity and venue.",
            "fields": fields(
                "max_teams",
                "mode",
                "venue",
                "rules",
            ),
        },
        {
            "key": "schedule",
            "title": "Schedule",
            "icon": "calendar",
            "description": "Set the registration, check-in and competition times.",
            "groups": [
                {
                    "key": "registration",
                    "title": "Registration",
                    "icon": "person-plus",
                    "description": "When teams can submit registration requests.",
                    "fields": fields(
                        "registration_start",
                        "registration_end",
                    ),
                },
                {
                    "key": "checkin",
                    "title": "Team check-in",
                    "icon": "check-circle",
                    "description": "Accepted teams confirm attendance before kickoff.",
                    "fields": fields(
                        "check_in_start",
                        "check_in_end",
                    ),
                },
                {
                    "key": "tournament",
                    "title": "Tournament",
                    "icon": "trophy",
                    "description": "When the competition will take place.",
                    "fields": fields(
                        "start_date",
                        "end_date",
                    ),
                },
            ],
        },
        {
            "key": "prizes",
            "title": "Prizes",
            "icon": "award",
            "description": "Set entry fees and how the prize pool is distributed.",
            "fields": fields(
                "entry_fee",
                "prize_pool",
                "first",
                "second",
                "third",
            ),
        },
    ]
    return render(
        request,
        "tournaments/editor.html",
        {
            "steps": steps,
            "form": form,
            "event": event,
            "title": "Edit tournament" if event else "Create tournament",
        },
    )


@login_required
@require_POST
def action(request, slug):
    event = get_object_or_404(visible(request.user), slug=slug)
    try:
        result = services.act(event.pk, request.user, request.POST, request.FILES)
    except ValidationError as error:
        messages.error(request, error.messages[0])
    except (ValueError, OverflowError, IntegrityError, Tournament.DoesNotExist):
        messages.error(request, "Entry unavailable. Refresh and try again.")
    else:
        messages.success(request, result)
    if request.POST.get("source") == "directory":
        return redirect(reverse("tournaments:list", query=request.GET))
    target = request.POST.get("panel", "entry")
    if target not in ("manage", "announcements", "entry", "participants", "overview", "bracket"):
        target = "overview"
    return redirect(event.get_absolute_url() + "#" + target)


@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def delete(request, slug):
    if not request.user.has_perm("tournaments.add_tournament"):
        raise Http404
    event = get_object_or_404(
        Tournament.objects.select_for_update(), slug=slug, organizer=request.user,
        status="draft", is_suspended=False,
    )
    if event.registrations.exists() or event.contests.exists():
        messages.error(request, "Drafts with entries or match history cannot be deleted.")
        return redirect(event)
    if request.method == "POST" and request.POST.get("confirm") == str(event.pk):
        title = event.title
        event.delete()
        messages.success(request, f'Draft "{title}" deleted.')
        return redirect("tournaments:dashboard")
    return render(request, "tournaments/delete_draft.html", {"event": event})


@login_required
@require_POST
def rate(request, slug):
    event = get_object_or_404(Tournament.objects.distinct(), slug=slug, status="completed",
                              registrations__status="accepted", registrations__lineup__player=request.user)
    score = request.POST.get("score")
    if score in {"1", "2", "3", "4", "5"}:
        TournamentRating.objects.update_or_create(tournament=event, player=request.user,
                                                 defaults={"score": int(score)})
        messages.success(request, "Rating saved.")
    else:
        messages.error(request, "Choose a score from 1 to 5.")
    return redirect(event)
