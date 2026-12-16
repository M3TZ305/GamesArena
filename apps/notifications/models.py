from django.conf import settings
from django.db import models
from django.utils import timezone


class Notification(models.Model):
    class Category(models.TextChoices):
        ACCOUNT = "account", "Account"
        ORGANIZER = "organizer", "Organizer"
        TEAM = "team", "Team"
        TOURNAMENT = "tournament", "Tournament"
        MATCH = "match", "Match"
        SYSTEM = "system", "System"

    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )

    category = models.CharField(
        max_length=20,
        choices=Category.choices,
        default=Category.SYSTEM,
    )

    priority = models.CharField(max_length=16, default="info", choices=[
        ("info", "Update"), ("important", "Important"), ("critical", "Urgent"),
        ("success", "Confirmed"), ("achievement", "Achievement")])
    action_kind = models.CharField(max_length=20, blank=True)
    reference = models.PositiveBigIntegerField(null=True, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    handled = models.BooleanField(default=False)
    title = models.CharField(max_length=150)

    message = models.TextField(max_length=1000)

    url = models.CharField(
        max_length=500,
        blank=True,
    )

    read_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ["-created_at", "-pk"]

        indexes = [
            models.Index(
                fields=["recipient", "read_at", "-created_at"],
                name="notif_recipient_read_idx",
            ),
        ]

    def __str__(self):
        return f"{self.recipient.username} - {self.title}"

    @property
    def is_read(self):
        return self.read_at is not None

    def mark_as_read(self):
        if self.read_at is None:
            now = timezone.now()

            Notification.objects.filter(
                pk=self.pk,
                read_at__isnull=True,
            ).update(read_at=now)

            self.refresh_from_db(fields=["read_at"])


class NotificationPreference(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notification_preferences",
    )

    in_app_enabled = models.BooleanField(default=True)

    channels = models.JSONField(default=dict, blank=True)
    email_enabled = models.BooleanField(default=True)

    def __str__(self):
        return f"{self.user.username} - Notification Preferences"

class ReminderDelivery(models.Model):
    recipient = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    token = models.CharField(max_length=150)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["recipient", "token"], name="unique_notice_delivery")]
