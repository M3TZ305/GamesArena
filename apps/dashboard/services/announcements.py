import logging

from django.conf import settings
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import User
from apps.games.models import PlayerGameProfile
from apps.notifications.channels import enabled
from apps.notifications.models import Notification
from apps.notifications.services.email import send_event_email
from apps.teams.models import Team, TeamMembership, TournamentRoster
from apps.tournaments.models import TournamentRegistration

from ..announcement_forms import AnnouncementForm
from ..models import Announcement
from .audit import record_audit

logger = logging.getLogger(__name__)


def audience_ids(data):
    key = data["audience"]
    if key == "user":
        return set(data["users"].values_list("pk", flat=True))
    if key == "team":
        return set(TeamMembership.objects.filter(team__in=data["teams"]).values_list("user_id", flat=True))
    if key == "games":
        result = set()
        # Test membership per game, then take the union across the selected games.
        for game in data["games"]:
            members = set(TeamMembership.objects.filter(team__game=game).values_list("user_id", flat=True))
            players = set(PlayerGameProfile.objects.filter(game=game).values_list("user_id", flat=True))
            if data["segment"] == "captains":
                result.update(Team.objects.filter(game=game).values_list("captain_id", flat=True))
            else:
                result.update({"all": players | members, "members": members,
                               "free": players - members}[data["segment"]])
        return result
    if key == "event":
        rows = TournamentRegistration.objects.filter(tournament=data["event"],
                                                       status__in=["accepted", "pending", "waitlist"])
        entry = data["entry"]
        if entry == "captains":
            return set(rows.values_list("team__captain_id", flat=True))
        if entry in ("accepted", "pending"):
            rows = rows.filter(status=entry)
        if entry == "unchecked":
            rows = rows.filter(status="accepted", checked_in_at=None)
        if entry == "players":
            return set(TournamentRoster.objects.filter(entry__in=rows.filter(status="accepted"))
                       .values_list("player_id", flat=True))
        return set(rows.values_list("team__members", flat=True))
    condition = {
        "all": Q(), "players": Q(groups__name="Player"), "free": Q(groups__name="Player", teams=None),
        "teams": Q(teams__isnull=False), "captains": Q(led_teams__isnull=False),
        "moderators": Q(groups__name="Moderator"), "organizers": Q(groups__name="Organizers"),
    }[key]
    users = User.objects.filter(condition)
    if key in ("players", "free"):
        users = users.filter(is_superuser=False).exclude(groups__name__in=["Administrator", "Moderator", "Organizers"])
    return set(users.values_list("pk", flat=True))


def plan(data, approved=None):
    ids = audience_ids(data)
    if approved is not None:
        ids.intersection_update(approved)
    topic = {"recruitment": "team", "reminder": "reminder"}.get(data["kind"])
    if not topic:
        topic = "tournament" if data["event"] or data["kind"] == "tournament" else "system"
    users = User.objects.filter(is_active=True, pk__in=ids).select_related(
        "notification_preferences", "player_card"
    ).order_by("pk")
    app, mail = [], []
    for user in users:
        prefs = getattr(user, "notification_preferences", None)
        if data["delivery"] != "email" and enabled(prefs, topic, "app"):
            app.append(user.pk)
        demo = getattr(getattr(user, "player_card", None), "demo_index", None) is not None
        if data["delivery"] != "in_app" and user.email and not demo and enabled(prefs, topic, "email"):
            mail.append(user)
    return app, mail, len(users)


def destination(data):
    if data["event"]:
        return data["event"].get_absolute_url()
    if data["link"] in ("teams", "tournaments"):
        return reverse(data["link"] + ":list")
    return ""


def deliver_mail(pk, users, title, message):
    for user in users:
        reason = "not accepted"
        try:
            if settings.EMAIL_BACKEND in {
                "django.core.mail.backends.console.EmailBackend",
                "django.core.mail.backends.dummy.EmailBackend",
                "django.core.mail.backends.filebased.EmailBackend",
            }:
                ok = False
                reason = "non-delivering email backend"
            else:
                ok = send_event_email(user, title, message) == 1
        except Exception as exc:
            # Isolate each recipient without logging email addresses or message bodies.
            ok = False
            reason = f"{type(exc).__name__} (SMTP {getattr(exc, 'smtp_code', '-')})"
        if not ok:
            logger.error("Announcement %s email submission failed for user %s: %s", pk, user.pk, reason)
        field = "email_count" if ok else "email_failed"
        Announcement.objects.filter(pk=pk).update(**{field: F(field) + 1})


def deliver(row, form, app, mail):
    data = form.cleaned_data
    kind = data["kind"]
    category = {"tournament": "tournament", "reminder": "tournament", "recruitment": "team"}.get(kind, "system")
    priority = "important" if kind in ("maintenance", "important") else "info"
    url = destination(data)
    Notification.objects.bulk_create([
        Notification(recipient_id=pk, title=data["title"], message=data["message"], category=category,
                     url=url, priority=priority, action_kind="notice_" + kind) for pk in app
    ])
    row.in_app_count = len(app)
    row.status = "sent"
    row.sent_at = timezone.now()
    row.save()
    if form.role != "organizer":
        record_audit(actor=row.author, action="announcement_sent", target=row,
                     description=f"{data['title']}; audience={data['audience']}; in-app={len(app)}; email requested={len(mail)}")
    if mail:
        transaction.on_commit(lambda: deliver_mail(row.pk, mail, data["title"], data["message"]), robust=True)


@transaction.atomic
def run_one(pk, now):
    row = Announcement.objects.select_for_update().filter(pk=pk, status="scheduled", scheduled_at__lte=now).first()
    if not row:
        return
    try:
        form = AnnouncementForm(row.author, row.payload, due=True) if row.author else None
    except PermissionDenied:
        form = None
    if form and form.is_valid() and form.send_at == row.scheduled_at:
        data = form.cleaned_data
        app, mail, _ = plan(data, row.recipients)
        if (app or mail) and not (data["timing"] == "before" and data["event"].start_date <= now):
            deliver(row, form, app, mail)
            return
    row.status = "blocked"
    row.save(update_fields=["status"])


def process_due(now, *, in_app_only=False):
    rows = Announcement.objects.filter(status="scheduled", scheduled_at__lte=now)
    if in_app_only:
        rows = rows.filter(payload__delivery="in_app")
    for pk in list(rows.values_list("pk", flat=True)):
        run_one(pk, now)
