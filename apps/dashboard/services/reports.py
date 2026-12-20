from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models.functions import Coalesce
from django.http import Http404
from django.shortcuts import get_object_or_404
from django.urls import reverse

from apps.notifications.services.in_app import create_notification
from apps.teams.models import Team
from apps.tournaments.models import Tournament
from ..models import Report


def recent_reports(user):
    return user.arena_reports.order_by(Coalesce("reviewed_at", "created_at").desc(), "-pk")


def report_target(user, kind, pk):
    """Use the public object's identity, never a client-provided display name."""
    if kind == "team":
        team = get_object_or_404(Team.objects.exclude(captain=user), pk=pk)
        return f"Team #{pk} · {team.name} [{team.tag}]"
    if kind == "player":
        player = get_object_or_404(
            get_user_model().objects.exclude(pk=user.pk),
            pk=pk, is_active=True, player_card__public=True,
        )
        return f"Player #{pk} · @{player.username}"
    if kind == "tournament":
        events = Tournament.objects.exclude(status="draft").exclude(organizer=user)
        event = get_object_or_404(events, pk=pk)
        return f"Tournament #{pk} · {event.title}"
    raise Http404


def notify_reporter(report):
    received = report.status == Report.Status.OPEN
    create_notification(
        recipient=report.reporter,
        title="Report received" if received else f"Report {report.get_status_display().lower()}",
        message=(f"We received report #{report.pk}. Our moderation team will review it."
                 if received else f"Report #{report.pk} has been updated. View the response in My reports."),
        url=reverse("dashboard:report") + f"?ticket={report.pk}#ticket-{report.pk}",
        mandatory=True,
    )


@transaction.atomic
def submit_report(reporter, form, target):
    data = form.cleaned_data
    category = dict(form.categories)[data["category"]]
    subject = f"{category} · {target or data['subject']}"
    report = Report.objects.create(
        reporter=reporter, subject=subject if len(subject) <= 100 else subject[:99] + "…",
        details=data["details"],
    )
    notify_reporter(report)
    moderators = get_user_model().objects.filter(
        is_active=True, groups__name="Moderator",
    ).exclude(pk=reporter.pk).prefetch_related("groups")
    for moderator in moderators:
        if moderator.has_perm("dashboard.view_report"):
            create_notification(
                recipient=moderator, title="New report for review",
                message=f"Report #{report.pk} · {category}",
                url=reverse("dashboard:record", args=["reports", report.pk]),
                priority="important",
            )
    return report
