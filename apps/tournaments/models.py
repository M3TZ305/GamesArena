from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models
from django.urls import reverse
from django.utils import timezone

from apps.arena import check_image, unique_slug


class Tournament(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        OPEN = "open", "Open"
        CLOSED = "closed", "Closed"
        ONGOING = "ongoing", "In progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    title = models.CharField(max_length=80)
    slug = models.SlugField(max_length=90, unique=True, editable=False)
    game = models.ForeignKey("games.Game", on_delete=models.PROTECT, related_name="tournaments")
    organizer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="events")
    banner = models.ImageField(upload_to="tournaments/", blank=True, validators=[check_image])
    description = models.TextField(max_length=800)
    rules = models.TextField(max_length=3000)
    max_teams = models.PositiveSmallIntegerField(choices=[(n, f"{n} teams") for n in (4, 8, 16)], default=8)
    prize_pool = models.DecimalField(max_digits=10, decimal_places=2, default=0, validators=[MinValueValidator(0)])
    registration_start = models.DateTimeField()
    registration_end = models.DateTimeField()
    start_date = models.DateTimeField()
    status = models.CharField(max_length=12, choices=Status, default=Status.DRAFT)
    winner = models.ForeignKey("teams.Team", null=True, blank=True, on_delete=models.PROTECT, related_name="titles")

    class Meta:
        ordering = ["start_date", "pk"]
        constraints = [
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

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.title)
        super().save(*args, **kwargs)

    @property
    def accepting(self):
        return (self.status == self.Status.OPEN and self.game.is_active
                and self.registration_start <= timezone.now() < self.registration_end)

    @property
    def phase(self):
        if self.status == self.Status.OPEN:
            if timezone.now() < self.registration_start:
                return "Scheduled"
            if not self.accepting:
                return "Closed"
        return self.get_status_display()

    def get_absolute_url(self):
        return reverse("tournaments:detail", args=[self.slug])

    def __str__(self):
        return self.title


class TournamentRegistration(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        ACCEPTED = "accepted", "Accepted"
        REJECTED = "rejected", "Declined"
        WITHDRAWN = "withdrawn", "Withdrawn"

    tournament = models.ForeignKey(Tournament, on_delete=models.CASCADE, related_name="registrations")
    team = models.ForeignKey("teams.Team", on_delete=models.PROTECT, related_name="registrations")
    status = models.CharField(max_length=10, choices=Status, default=Status.PENDING)
    registered_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True)
    rejection_reason = models.CharField(max_length=200, blank=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["tournament", "team"], name="one_team_per_event")]
