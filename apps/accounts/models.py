from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class User(AbstractUser):
    email = models.EmailField(unique=True)

    def __str__(self):
        return self.username


class Profile(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )

    gaming_name = models.CharField(max_length=50, blank=True)
    avatar = models.ImageField(upload_to="profiles/avatars/", blank=True)
    cover_image = models.ImageField(upload_to="profiles/covers/", blank=True)
    date_of_birth = models.DateField(null=True, blank=True)
    country = models.CharField(max_length=100, blank=True)
    bio = models.TextField(max_length=500, blank=True)
    discord_username = models.CharField(max_length=100, blank=True)
    steam_profile = models.URLField(max_length=255, blank=True)

    def __str__(self):
        return self.gaming_name or self.user.username


class OrganizerApplication(models.Model):
    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        APPROVED = "approved", "Approved"
        REJECTED = "rejected", "Rejected"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="organizer_applications",
    )

    reason = models.TextField(max_length=1000)
    experience = models.TextField(max_length=1000, blank=True)

    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )

    admin_note = models.TextField(max_length=1000, blank=True)

    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        related_name="reviewed_organizer_applications",
        null=True,
        blank=True,
    )

    created_at = models.DateTimeField(auto_now_add=True)
    reviewed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]  # noqa: RUF012

        permissions = [  # noqa: RUF012
            (
                "review_organizer_application",
                "Can review organizer applications",
            ),
        ]

        constraints = [  # noqa: RUF012
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(status="pending"),
                name="unique_pending_organizer_application",
            ),
        ]

    def __str__(self):
        return f"{self.user.username} - {self.get_status_display()}"


class EmailVerification(models.Model):
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="email_verification",
    )

    email = models.EmailField()
    code_hash = models.CharField(max_length=64, blank=True)
    nonce = models.CharField(max_length=64, blank=True)
    expires_at = models.DateTimeField(null=True, blank=True)
    last_sent_at = models.DateTimeField(null=True, blank=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    send_history = models.JSONField(default=list, blank=True)
    verified_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return f"Email verification for user {self.user_id}"