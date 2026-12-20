from django.contrib.auth.decorators import login_required, permission_required
from django.core.paginator import Paginator
from django.utils import timezone
from django.shortcuts import render, get_object_or_404
from django.db.models import Count, Q
from apps.tournaments.services import checklist
from ..services.workspace import event_summary, events, health
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET
from apps.tournaments.models import TournamentRegistration as Entry
from ..permissions import dashboard_role_required
from ..services.workspace import disputes, metric, prepare


@never_cache
@login_required
@require_GET
@dashboard_role_required("organizer")
@permission_required("tournaments.add_tournament", raise_exception=True)
def overview(request):
    owned = request.user.events.all()
    slug = request.GET.get("event")
    context = {"choices": owned.only("title", "slug", "season_key", "start_date")}
    if slug:
        event = get_object_or_404(events(owned), slug=slug)
        event.health = health(event)
        owned = owned.filter(pk=event.pk)
        context.update(
            event=event,
            desk=event.registrations.filter(status__in=["pending", "accepted"]).select_related("team").order_by("-status", "registered_at"),
            panels=[
                ("manage", "Registrations", "card-checklist"), ("participants", "Check-in", "person-check"),
                ("bracket", "Matches & results", "diagram-3"), ("prizes", "Prizes", "trophy"),
                ("announcements", "Announcements", "megaphone"),
            ],
        )
        if event.status in {"open", "closed"}:
            targets = ["overview", "manage", "manage", "manage", "participants", "participants"]
            context["checks"] = [(label, ok, target) for (label, ok), target in zip(checklist(event), targets)]
    live = owned.filter(status="ongoing", is_suspended=False)
    pending = Entry.objects.filter(tournament__in=owned, status="pending")
    disputed = disputes().filter(tournament__in=owned)
    selection = request.GET.get("view", "all")
    if selection not in {"all", "live", "pending", "disputed"}:
        selection = "all"
    context["portfolio"] = event_summary(owned)
    context["numbers"] = Entry.objects.filter(tournament__in=owned).aggregate(
        total=Count("pk"), pending=Count("pk", filter=Q(status="pending")), accepted=Count("pk", filter=Q(status="accepted")),
        attended=Count("pk", filter=Q(status="accepted", checked_in_at__isnull=False)),
        waitlist=Count("pk", filter=Q(status="waitlist")), teams=Count("team", distinct=True, filter=Q(status="accepted")),
    )
    context["numbers"].update(owned.aggregate(
        games=Count("game", distinct=True),
        upcoming=Count("pk", filter=Q(status__in=["open", "closed"], is_suspended=False,
                                     start_date__gt=timezone.now())),
    ))
    subsets = {"live": live, "pending": owned.filter(pk__in=pending.values("tournament_id")),
               "disputed": owned.filter(pk__in=disputed.values("tournament_id"))}
    qs = subsets.get(selection, owned)
    page = None
    if not slug:
        page = Paginator(qs.order_by("-start_date"), 9).get_page(request.GET.get("page"))
        page.object_list = prepare(page.object_list)
    return render(request, "dashboard/organizer.html", {
        "dashboard_role": "organizer", "active_page": "organizer", "page_title": "Tournament control",
        **context, "page_obj": page, "selection": selection,
        "cards": [
            metric("Confirmed teams", context["numbers"]["teams"], "people", "#insights") if slug else
            metric("All tournaments", context["portfolio"]["total"], "trophy", "?view=all"),
            metric("Live now", live.count(), "broadcast", "#insights" if slug else "?view=live", tone="green"),
            metric("Pending entries", context["numbers"]["pending"], "clipboard-check", "#desk" if slug else "?view=pending", tone="gold"),
            metric("Open disputes", disputed.count(), "flag", event.get_absolute_url() + "#bracket" if slug else "?view=disputed", tone="red"),
        ],
    })
