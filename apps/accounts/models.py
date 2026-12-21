from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.templatetags.static import static
from django.utils.crypto import salted_hmac


class User(AbstractUser):
    COMPETITION_STAFF = ("Moderator", "Organizers")
    email = models.EmailField(unique=True)
    session_version = models.PositiveBigIntegerField(default=0)

    @property
    def competition_staff(self):
        return self.groups.filter(name__in=self.COMPETITION_STAFF).exists()

    def _get_session_auth_hash(self, secret=None):
        if self.session_version == 0:
            return super()._get_session_auth_hash(secret=secret)

        return salted_hmac(
            "gamearena.account.session",
            f"{self.password}:{self.session_version}",
            secret=secret,
            algorithm="sha256",
        ).hexdigest()

    def __str__(self):
        return self.username


class Profile(models.Model):
    LOGOS = (
        ("default", "Arena helmet"), ("wolf", "Night wolf"), ("wings", "Sky blade"),
        ("claw", "Ember claw"), ("rose", "Crimson rose"), ("mage", "Crystal mage"),
        ("star", "Arcane star"), ("blades", "Twin blades"), ("potion", "Elixir"),
        ("frost", "Glacier"), ("shadow", "Shadow"),
    )
    avatar_logo = models.CharField(max_length=12, choices=LOGOS, default="default")

    @property
    def avatar_url(self):
        if self.avatar:
            return self.avatar.url
        key = self.avatar_logo if self.avatar_logo in dict(self.LOGOS) else "default"
        return static(f"accounts/avatars/{key}.png")

    @property
    def season_variant(self):
        from apps.games.catalog import ART_VARIANTS

        return ART_VARIANTS.get(self.season_art) if not self.cover_image else None

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="profile",
    )

    gaming_name = models.CharField(max_length=50, blank=True)
    avatar = models.ImageField(upload_to="profiles/avatars/", blank=True)
    cover_image = models.ImageField(upload_to="profiles/covers/", blank=True)
    season_art = models.CharField(max_length=100, blank=True, editable=False)

    @property
    def cover_url(self):
        if self.cover_image:
            return self.cover_image.url
        return static(self.season_art) if self.season_art else ""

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


class PermissionOverride(models.Model):
    class Effect(models.TextChoices):
        ALLOW = "allow", "Allow"
        DENY = "deny", "Deny"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="permission_overrides",
    )
    permission = models.ForeignKey(
        "auth.Permission",
        on_delete=models.CASCADE,
    )
    effect = models.CharField(
        max_length=5,
        choices=Effect.choices,
    )

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["user", "permission"],
                name="unique_user_permission_override",
            ),
        ]

    def __str__(self):
        return (
            f"{self.user.username} - "
            f"{self.permission.codename} - "
            f"{self.effect}"
        )