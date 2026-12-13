from django.conf import settings
from django.db import models
from django.urls import reverse

from apps.arena import check_image, unique_slug


class Team(models.Model):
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
