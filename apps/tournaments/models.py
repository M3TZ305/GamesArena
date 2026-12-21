from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.arena import check_image, unique_slug
from gamearena.storage import match_evidence_storage
from .rules import match_rules


class Tournament(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"
        ONGOING = "ongoing", "In progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    REGIONS = [("sa", "Saudi Arabia"), ("gcc", "GCC"), ("mena", "MENA"), ("global", "Global")]
    PLATFORMS = [("pc", "PC"), ("ps", "PlayStation"), ("xbox", "Xbox"), ("cross", "Crossplay"), ("console", "Console")]
    region = models.CharField(max_length=10, choices=REGIONS, default="sa")
    platform = models.CharField(max_length=10, choices=PLATFORMS, blank=True)
    mode = models.CharField(max_length=8, choices=[("online", "Online"), ("lan", "LAN")], default="online")
    venue = models.CharField(max_length=120, blank=True)
    end_date = models.DateTimeField(null=True, blank=True)
    check_in_start = models.DateTimeField(null=True, blank=True)
    check_in_end = models.DateTimeField(null=True, blank=True)
    featured = models.BooleanField(default=False)
    is_suspended = models.BooleanField(default=False)
    recruiting = models.ManyToManyField("teams.Team", blank=True, related_name="recruiting_for")
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    game_mode = models.ForeignKey("games.GameMode", on_delete=models.PROTECT, null=True, blank=True,
                                  related_name="events")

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

    title = models.CharField(max_length=80)
    slug = models.SlugField(max_length=90, unique=True, editable=False)
    game = models.ForeignKey("games.Game", on_delete=models.PROTECT, related_name="tournaments")
    organizer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="events")
    banner = models.ImageField(upload_to="tournaments/", blank=True, validators=[check_image])
    description = models.TextField(max_length=800)
    rules = models.TextField(max_length=3000)
    max_teams = models.PositiveSmallIntegerField(choices=[(n, f"{n} teams") for n in (4, 8, 16, 32)], default=8)
    season_key = models.CharField(max_length=80, unique=True, null=True, editable=False)
    entry_fee = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    prize_pool = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    registration_start = models.DateTimeField()
    registration_end = models.DateTimeField()
    start_date = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status, default=Status.DRAFT)
    winner = models.ForeignKey("teams.Team", null=True, blank=True, on_delete=models.PROTECT, related_name="titles")

    class Meta:
        ordering = ["start_date", "pk"]
        constraints = [
            models.CheckConstraint(condition=models.Q(entry_fee__gte=0), name="nonnegative_entry_fee"),
            models.CheckConstraint(condition=models.Q(prize_pool__gte=0), name="nonnegative_pool"),
            models.CheckConstraint(condition=models.Q(registration_start__lt=models.F("registration_end"),
                                                       registration_end__lte=models.F("start_date")),
                                   name="valid_event_window"),
        ]

    def clean(self):
        if self.registration_start and self.registration_end and self.registration_start >= self.registration_end:
            raise ValidationError({"registration_end": "Choose a time after registration opens."})
        if self.start_date and self.registration_end and self.start_date < self.registration_end:
            raise ValidationError({"start_date": "The tournament cannot start before registration closes."})

        if self.end_date and self.start_date and self.end_date <= self.start_date:
            raise ValidationError({"end_date": "End time must be after the start."})
        if self.check_in_start or self.check_in_end:
            if not (self.check_in_start and self.check_in_end and self.registration_end and self.start_date
                    and self.registration_end <= self.check_in_start < self.check_in_end <= self.start_date):
                raise ValidationError({"check_in_end": "Set both times between registration close and the start."})
        if self.mode == "lan" and not self.venue.strip():
            raise ValidationError({"venue": "Enter the LAN venue."})

    @property
    def match_rules(self):
        return match_rules(self.game.slug, self.capacity)

    @property
    def organizer_rules(self):
        return "" if self.rules == "\n".join(self.match_rules) else self.rules

    @property
    def device(self):
        return self.get_platform_display() or self.game.get_platform_display()

    @property
    def checking_in(self):
        return bool(self.check_in_start and self.check_in_start <= timezone.now() < self.check_in_end)

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.title)
        super().save(*args, **kwargs)

    @property
    def accepting(self):
        return (not self.is_suspended
                and self.status == self.Status.OPEN and self.game.is_active
                and self.registration_start <= timezone.now() < self.registration_end)

    @property
    def phase(self):
        if self.is_suspended:
            return "Suspended"

        if self.status == self.Status.OPEN:
            if timezone.now() < self.registration_start:
                return "Scheduled"
            if not self.accepting:
                return "Closed"
        return self.get_status_display()

    def get_absolute_url(self):
        return reverse("tournaments:detail", args=[self.slug])

    @property
    def display_title(self):
        if not self.season_key:
            return self.title
        return self.title.partition(" | ")[0].split(" · ", 1)[-1]

    @property
    def slots_left(self):
        return max(self.max_teams - self.filled, 0)

    def __str__(self):
        return self.title


class TournamentRegistration(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Declined"
        WAITLIST = "waitlist", "Waitlisted"
        WITHDRAWN = "withdrawn", "Withdrawn"

    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name="registrations")
    team = models.ForeignKey("teams.Team", on_delete=models.PROTECT, related_name="registrations")
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    checked_in_at = models.DateTimeField(null=True, blank=True)
    offer_until = models.DateTimeField(null=True, blank=True)
    placement = models.PositiveSmallIntegerField(null=True, blank=True, editable=False)
    registered_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True)
    rejection_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tournament", "team"], name="one_team_per_event"),
            models.UniqueConstraint(fields=["tournament", "placement"], name="one_team_per_place"),
            models.CheckConstraint(condition=models.Q(placement__gte=1), name="positive_placement"),
        ]


class TournamentAnnouncement(models.Model):
    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name="announcements")
    body = models.TextField(max_length=1500)
    pinned = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-pinned", "-created_at"]


class TournamentPrize(models.Model):
    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name="prizes")
    place = models.PositiveSmallIntegerField()
    amount = models.DecimalField(max_digits=10, decimal_places=2, validators=[MinValueValidator(0)])

    class Meta:
        ordering = ["place"]
        constraints = [models.UniqueConstraint(fields=["tournament", "place"], name="unique_prize_place")]


class Contest(models.Model):
    tournament = models.ForeignKey(Tournament, related_name="contests", on_delete=models.CASCADE)
    stage = models.PositiveSmallIntegerField()
    slot = models.PositiveSmallIntegerField()
    left = models.ForeignKey(TournamentRegistration, related_name="+", on_delete=models.CASCADE)
    right = models.ForeignKey(TournamentRegistration, related_name="+", on_delete=models.CASCADE)
    left_score = models.PositiveSmallIntegerField(null=True)
    right_score = models.PositiveSmallIntegerField(null=True)
    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="+", on_delete=models.PROTECT, null=True)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="+", on_delete=models.PROTECT, null=True)
    proof = models.ImageField(
        upload_to="results/",
        storage=match_evidence_storage,
        blank=True,
        validators=[check_image],
    )
    dispute = models.CharField(max_length=300, blank=True)

    class Meta:
        ordering = ["-stage", "slot"]
        constraints = [models.UniqueConstraint(fields=["tournament", "stage", "slot"], name="unique_contest")]

    @property
    def label(self):
        return {2: "Grand final", 3: "Bronze playoff", 4: "Semifinal"}.get(self.stage, f"Round of {self.stage}")


class TournamentBookmark(models.Model):
    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name="bookmarks")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="saved_events")

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tournament", "user"], name="unique_event_bookmark")]


class TournamentRating(models.Model):
    tournament = models.ForeignKey(Tournament, related_name="ratings", on_delete=models.CASCADE)
    player = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    score = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tournament", "player"], name="one_event_rating"),
            models.CheckConstraint(condition=models.Q(score__range=(1, 5)), name="valid_event_rating"),
        ]
