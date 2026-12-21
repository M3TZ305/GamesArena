from datetime import timedelta

from django import forms
from django.core.exceptions import PermissionDenied
from django.utils import timezone

from apps.accounts.models import User
from apps.games.models import Game
from apps.teams.models import Team
from apps.tournaments.models import Contest, Tournament

from .forms import ManagementFormMixin
from .models import Report
from .permissions import get_dashboard_role


AUDIENCES = {
    "user": "Specific users", "all": "Everyone · all active accounts",
    "players": "All players", "free": "Players without a team",
    "teams": "All team members", "team": "Selected teams", "captains": "Team captains",
    "games": "By game", "event": "By tournament",
    "organizers": "Organizers", "moderators": "Moderators",
}
KINDS = {
    "general": "General", "tournament": "Tournament", "reminder": "Reminder",
    "important": "Important", "maintenance": "Maintenance",
    "game": "Game update", "recruitment": "Recruitment",
}


def scope(actor):
    role = get_dashboard_role(actor)
    users = User.objects.filter(is_active=True).order_by("username")
    events = Tournament.objects.exclude(status="draft").select_related("game").order_by("-start_date")
    if role == "administrator" and actor.has_perms([
        "notifications.view_notification", "notifications.add_notification",
    ]):
        return role, list(AUDIENCES), users, events
    if role == "organizer" and actor.has_perm("tournaments.add_tournament"):
        return role, ["event"], users.none(), events.filter(organizer=actor)
    if role == "moderator":
        allowed = []
        if actor.has_perm("dashboard.view_report"):
            allowed.append("user")
        if actor.has_perm("tournaments.view_contest"):
            allowed.append("event")
        if allowed:
            reports = Report.objects.filter(status__in=["open", "escalated"])
            disputes = Contest.objects.filter(reviewer=None).exclude(dispute="")
            users = users.filter(pk__in=reports.values("reporter_id")) if "user" in allowed else users.none()
            events = events.filter(pk__in=disputes.values("tournament_id")) if "event" in allowed else events.none()
            return role, allowed, users, events
    raise PermissionDenied


def multiple(model):
    return forms.ModelMultipleChoiceField(queryset=model.objects.none(), required=False,
                                          widget=forms.CheckboxSelectMultiple)


class AnnouncementForm(ManagementFormMixin, forms.Form):
    audience = forms.ChoiceField()
    users = multiple(User)
    teams = multiple(Team)
    games = multiple(Game)
    segment = forms.ChoiceField(choices=[
        ("all", "All players"), ("members", "With a team"), ("free", "Without a team"),
        ("captains", "Team captains"),
    ], required=False)
    event = forms.ModelChoiceField(queryset=Tournament.objects.none(), required=False,
                                   empty_label="Choose a tournament")
    entry = forms.ChoiceField(choices=[
        ("registered", "All current registrations"), ("accepted", "Accepted teams"),
        ("pending", "Pending teams"), ("captains", "Captains"), ("players", "Confirmed lineups"),
        ("unchecked", "Accepted · not checked in"),
    ], required=False)
    kind = forms.ChoiceField(choices=KINDS.items(), label="Announcement type")
    link = forms.ChoiceField(choices=[
        ("none", "No link"), ("event", "Tournament details"), ("teams", "Browse teams"),
        ("tournaments", "Browse tournaments"),
    ])
    title = forms.CharField(max_length=150)
    message = forms.CharField(max_length=1000, widget=forms.Textarea(attrs={"rows": 4}))
    delivery = forms.ChoiceField(choices=[
        ("in_app", "In-app notification"), ("email", "Email"), ("both", "In-app and email"),
    ])
    timing = forms.ChoiceField(choices=[
        ("now", "Send now"), ("later", "Schedule for later"), ("before", "Before tournament starts"),
    ])
    when = forms.DateTimeField(required=False, label="Send at · Riyadh",
                               widget=forms.DateTimeInput(attrs={"type": "datetime-local"}))
    hours = forms.TypedChoiceField(required=False, coerce=int, label="Lead time",
                                   choices=[(1, "1 hour"), (6, "6 hours"), (24, "24 hours")])

    def __init__(self, actor, *args, due=False, **kwargs):
        super().__init__(*args, **kwargs)
        self.due = due
        self.role, audiences, users, events = scope(actor)
        self.fields["audience"].choices = [(key, AUDIENCES[key]) for key in audiences]
        self.fields["users"].queryset = users
        self.fields["event"].queryset = events
        if self.role == "administrator":
            self.fields["teams"].queryset = Team.objects.select_related("game").order_by("name")
            self.fields["games"].queryset = Game.objects.filter(is_active=True).order_by("name")
        else:
            self.fields["kind"].choices = [(k, v) for k, v in KINDS.items() if k != "maintenance"]
        if self.role == "moderator":
            self.fields["timing"].choices = [("now", "Send now")]
            self.fields["delivery"].choices = [("in_app", "In-app notification")]
        for name in ("games", "teams", "users"):
            self.fields[name].widget.attrs.clear()
        self.fields["teams"].label_from_instance = lambda t: f"{t.name} · {t.game.name}"
        self.fields["event"].label_from_instance = lambda e: f"{e.title} · {e.game.name} · {timezone.localtime(e.start_date):%d %b %Y}"

    def clean(self):
        data = super().clean()
        audience = data.get("audience")
        needed = {"user": ["users"], "team": ["teams"], "games": ["games", "segment"],
                  "event": ["event", "entry"]}.get(audience, [])
        if data.get("link") == "event" or data.get("timing") == "before":
            needed = [*needed, "event"]
        if data.get("timing") == "later":
            needed.append("when")
        if data.get("timing") == "before":
            needed.append("hours")
        for name in set(needed):
            if not data.get(name) and name not in self.errors:
                self.add_error(name, "Choose a value to continue.")
        if self.errors:
            return data
        if self.role == "moderator" and audience == "user" and len(data["users"]) != 1:
            self.add_error("users", "Select one reporter at a time.")
        if audience == "event" or data["timing"] == "before":
            data["link"] = "event"
        event = data.get("event") if "event" in needed else None
        data["event"] = event
        if event and audience == "games" and {g.pk for g in data["games"]} != {event.game_id}:
            self.add_error("event", "Choose only the game for this tournament.")
        self.send_at = None
        if data["timing"] == "later":
            self.send_at = data["when"]
        elif data["timing"] == "before":
            self.send_at = event.start_date - timedelta(hours=data["hours"])
            if event.status not in ("open", "closed") or event.is_suspended:
                self.add_error("event", "Choose an upcoming, available tournament.")
        if self.send_at and not self.due and self.send_at <= timezone.now():
            self.add_error("timing", "Choose a future delivery time.")
        if "\n" in data["title"] or "\r" in data["title"]:
            self.add_error("title", "Use a single line.")
        return data

    def audience_label(self):
        d = self.cleaned_data
        key = d["audience"]
        parts = [AUDIENCES[key]]
        if key in ("user", "team", "games"):
            field = {"user": "users", "team": "teams", "games": "games"}[key]
            parts.append(", ".join(str(item) for item in d[field]))
        if key in ("games", "event"):
            field = "segment" if key == "games" else "entry"
            parts.append(dict(self.fields[field].choices)[d[field]])
        if d["event"]:
            parts.append(d["event"].title)
        return " · ".join(parts)
