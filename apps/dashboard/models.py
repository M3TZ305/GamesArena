from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


class AuditLog(models.Model):
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="dashboard_audit_logs",
    )

    actor_username = models.CharField(max_length=150)

    action = models.CharField(max_length=100)

    target_type = models.CharField(
        max_length=100,
        blank=True,
    )

    target_id = models.CharField(
        max_length=100,
        blank=True,
    )

    description = models.TextField(
        max_length=1000,
        blank=True,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    class Meta:
        ordering = ["-created_at", "-pk"]

        indexes = [
            models.Index(
                fields=["actor", "-created_at"],
                name="audit_actor_date_idx",
            ),

            models.Index(
                fields=["action", "-created_at"],
                name="audit_action_date_idx",
            ),
        ]

    def __str__(self):
        return f"{self.actor_username} - {self.action}"


class PlatformSettings(models.Model):
    platform_name = models.CharField(
        max_length=70,
        default="GameArena",
    )
    support_email = models.EmailField(blank=True)
    announcement = models.CharField(
        max_length=500,
        blank=True,
    )

    # Platform controls
    maintenance_mode = models.BooleanField(default=False)
    registration_enabled = models.BooleanField(default=True)
    organizer_applications_enabled = models.BooleanField(
        default=True,
    )
    team_creation_enabled = models.BooleanField(default=True)
    tournament_creation_enabled = models.BooleanField(
        default=True,
    )
    tournament_registration_enabled = models.BooleanField(
        default=True,
    )

    # Moderation settings
    default_ban_days = models.PositiveSmallIntegerField(
        default=7,
        validators=[
            MinValueValidator(1),
            MaxValueValidator(365),
        ],
    )
    custom_bans_enabled = models.BooleanField(default=True)
    permanent_bans_enabled = models.BooleanField(default=True)

    # Organizer settings
    organizer_minimum_age = models.PositiveSmallIntegerField(
        default=18,
        validators=[
            MinValueValidator(18),
            MaxValueValidator(100),
        ],
    )
    organizer_cooldown_days = models.PositiveSmallIntegerField(
        default=7,
        validators=[
            MinValueValidator(0),
            MaxValueValidator(365),
        ],
    )
    organizer_profile_required = models.BooleanField(default=True)
    organizer_discord_required = models.BooleanField(default=True)

    # Metadata
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Platform Settings"
        verbose_name_plural = "Platform Settings"

    def __str__(self):
        return self.platform_name

class Report(models.Model):
    class Status(models.TextChoices):
        OPEN = "open", "Open"
        ESCALATED = "escalated", "Escalated"
        RESOLVED = "resolved", "Resolved"
        DISMISSED = "dismissed", "Dismissed"

    reporter = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="arena_reports")
    subject = models.CharField(max_length=100)
    details = models.TextField(max_length=1200)
    status = models.CharField(max_length=12, choices=Status, default=Status.OPEN)
    reviewer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+")
    response = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ["-created_at"]
        permissions = [
            ("suspend_account", "Activate or deactivate accounts"),
            ("end_sessions", "Sign users out"),
            ("send_reset", "Send password reset links"),
            ("disband_team", "Disband teams"),
            ("cancel_event", "Cancel tournaments"),
            ("permanent_ban", "Issue permanent bans"),
            ("resolve_dispute", "Resolve disputed matches"),
            ("export_records", "Export permitted records"),
        ]

    def __str__(self):
        return self.subject


class Announcement(models.Model):
    class Status(models.TextChoices):
        DRAFT = "draft", "Draft"
        SCHEDULED = "scheduled", "Scheduled"
        SENT = "sent", "Sent"
        CANCELLED = "cancelled", "Cancelled"
        BLOCKED = "blocked", "Needs review"

    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    status = models.CharField(max_length=12, choices=Status, default=Status.DRAFT)
    submission = models.UUIDField(unique=True)
    payload = models.JSONField()
    audience_label = models.TextField()
    recipients = models.JSONField(default=list)
    scheduled_at = models.DateTimeField(null=True, db_index=True)
    sent_at = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    in_app_count = models.PositiveIntegerField(default=0)
    email_count = models.PositiveIntegerField(default=0)
    email_failed = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["-pk"]
