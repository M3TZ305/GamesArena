from django.conf import settings
from django.db import models
from django.urls import reverse

from apps.games.models import PlayerGameProfile
from apps.arena import check_image, unique_slug


class Team(models.Model):
    reserve_slots = models.PositiveSmallIntegerField(default=0, choices=[(n, str(n)) for n in range(4)])

    @property
    def roster_limit(self):
        return self.capacity + self.reserve_slots

    @property
    def active_ban(self):
        return self.bans.active().first()

    def supports(self, event):
        return self.game_id == event.game_id and (
            self.capacity == event.capacity or
            (self.game.slug == "fortnite" and event.capacity in (2, 4) and self.roster_limit >= event.capacity)
        )

    demo_index = models.PositiveSmallIntegerField(null=True, editable=False, unique=True)
    game_mode = models.ForeignKey("games.GameMode", on_delete=models.PROTECT, null=True, blank=True,
                                  related_name="teams")
    GOALS = [("casual", "Casual"), ("competitive", "Competitive"), ("events", "Tournament focused")]
    goal = models.CharField(max_length=16, choices=GOALS, blank=True)
    platform = models.CharField(max_length=16, choices=PlayerGameProfile.PLATFORMS, blank=True)
    skill = models.CharField(max_length=20, choices=PlayerGameProfile.SKILLS, blank=True)
    region = models.CharField(max_length=16, choices=PlayerGameProfile.REGIONS, blank=True)
    language = models.CharField(max_length=32, blank=True)
    saved_by = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="saved_teams", blank=True)
    wanted_roles = models.ManyToManyField("games.GameRole", blank=True, related_name="recruiters")

    @property
    def capacity(self):
        return self.game_mode.team_size if self.game_mode_id else self.game.team_size

    @property
    def format_label(self):
        if self.game_mode_id:
            return self.game_mode.name
        if self.game.slug == "fortnite":
            return "Squad" if self.capacity == 4 else "Duo"
        return f"{self.capacity}v{self.capacity}"

    name = models.CharField(max_length=50, unique=True)
    tag = models.CharField(max_length=5, unique=True)
    slug = models.SlugField(max_length=90, unique=True, editable=False)
    game = models.ForeignKey("games.Game", on_delete=models.PROTECT, related_name="teams")
    captain = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="led_teams")
    members = models.ManyToManyField(settings.AUTH_USER_MODEL, through="TeamMembership", related_name="teams")
    logo = models.ImageField(upload_to="teams/", blank=True, validators=[check_image])
    description = models.TextField(max_length=400, blank=True)
    is_recruiting = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "pk"]
        constraints = [models.UniqueConstraint(models.functions.Lower("name"), name="unique_team_name")]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.name)
        self.tag = self.tag.upper()
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        return reverse("teams:detail", args=[self.slug])

    def __str__(self):
        return self.name


class TeamMembership(models.Model):
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="roster")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    role = models.ForeignKey("games.GameRole", on_delete=models.SET_NULL, null=True, blank=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "user"], name="one_team_membership")]


class TeamRequest(models.Model):
    class Kind(models.TextChoices):
        INVITE = "invite", "Invitation"
        JOIN = "join", "Join request"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Declined"
        CANCELLED = "cancelled", "Cancelled"

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="requests")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="team_requests")
    kind = models.CharField(max_length=8, choices=Kind)
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    responded_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "user"], condition=models.Q(status="pending"),
                                                name="one_pending_team_request")]


class TeamAvailability(models.Model):
    WINDOWS = [(s, s) for s in ("Mornings", "Afternoons", "Evenings", "Nights")]
    DAYS = [(s, s) for s in ("Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday")]
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="schedule")
    day = models.CharField(max_length=10, choices=DAYS)
    window = models.CharField(max_length=12, choices=WINDOWS)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["team", "day", "window"], name="unique_play_time")]


class TeamActivity(models.Model):
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="activity")
    message = models.TextField()
    private = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]


class TeamReadiness(models.Model):
    entry = models.ForeignKey("tournaments.TournamentRegistration", on_delete=models.CASCADE,
                              related_name="ready_checks")
    starts = models.DateTimeField()
    ends = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    current = models.BooleanField(default=True)

    class Meta:
        ordering = ["-pk"]
        constraints = [models.UniqueConstraint(fields=["entry"], condition=models.Q(current=True),
                                               name="unique_active_ready_check")]


class Attendance(models.Model):
    round = models.ForeignKey(TeamReadiness, on_delete=models.CASCADE, related_name="answers")
    player = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    answer = models.CharField(max_length=12, choices=[("pending", "Pending"), ("ready", "Ready"),
                                                     ("unavailable", "Unavailable")], default="pending")
    answered_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["round", "player"], name="unique_ready_answer")]


class PlayerCard(models.Model):
    availability = models.CharField(max_length=12, blank=True, choices=[
        ("looking", "Looking for a team"), ("offers", "Open to offers"),
        ("team", "In a team"), ("away", "Unavailable")])
    pinned = models.ManyToManyField("tournaments.Tournament", blank=True, related_name="+")
    previous_handle = models.CharField(max_length=150, null=True, editable=False, unique=True)
    watchers = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="watched_players", blank=True)
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="player_card")
    public = models.BooleanField(default=False)
    demo_index = models.PositiveSmallIntegerField(null=True, editable=False, unique=True)

    def get_absolute_url(self):
        return reverse("teams:player", args=[self.user.username])

    def __str__(self):
        return self.user.username


class CareerEvent(models.Model):
    player = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="career")
    team = models.ForeignKey(Team, on_delete=models.SET_NULL, null=True)
    team_name = models.CharField(max_length=50)
    action = models.CharField(max_length=12, choices=[("left", "Left"), ("captain", "Became captain of")])
    joined = models.DateTimeField(null=True)
    happened = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-happened", "-pk"]


class TournamentRoster(models.Model):
    entry = models.ForeignKey("tournaments.TournamentRegistration", on_delete=models.CASCADE,
                              related_name="lineup")
    player = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="appearances")
    role = models.CharField(max_length=40, blank=True)
    captain = models.BooleanField(default=False)
    approved_at = models.DateTimeField()

    class Meta:
        constraints = [models.UniqueConstraint(fields=["entry", "player"], name="one_player_per_lineup")]


class Friendly(models.Model):
    host = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="outgoing_friendlies")
    guest = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="incoming_friendlies")
    starts = models.DateTimeField()
    status = models.CharField(max_length=10, default="pending", choices=[
        ("pending", "Pending"), ("accepted", "Accepted"), ("declined", "Declined"), ("cancelled", "Cancelled")])

    class Meta:
        ordering = ["starts"]
        constraints = [
            models.CheckConstraint(condition=~models.Q(host=models.F("guest")), name="friendly_opponents"),
            models.UniqueConstraint(fields=["host", "guest", "starts"],
                                    condition=models.Q(status__in=["pending", "accepted"]), name="unique_friendly"),
        ]
