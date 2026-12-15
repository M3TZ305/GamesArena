from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class BanQuerySet(models.QuerySet):

    def active(self):
        return self.filter(
            revoked_at__isnull=True
        ).filter(
            Q(expires_at__isnull=True)
            | Q(expires_at__gt=timezone.now())
        )


class Ban(models.Model):

    banned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )

    reason = models.TextField(max_length=500)

    created_at = models.DateTimeField(auto_now_add=True)

    expires_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    revoked_at = models.DateTimeField(
        null=True,
        blank=True,
    )

    revoked_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="+",
    )

    revoke_reason = models.TextField(
        max_length=500,
        blank=True,
    )

    objects = BanQuerySet.as_manager()

    class Meta:
        abstract = True
        ordering = ["-created_at", "-pk"]

    @property
    def is_active(self):
        return (
            self.revoked_at is None
            and (
                self.expires_at is None
                or self.expires_at > timezone.now()
            )
        )

    @property
    def status(self):
        if self.revoked_at:
            return "Revoked"

        return "Active" if self.is_active else "Expired"

    @property
    def reference(self):
        return f"{self._meta.model_name.upper()}-{self.pk}"


class UserBan(Ban):

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="bans",
    )

    def __str__(self):
        return f"{self.user} - {self.status}"


class TeamBan(Ban):

    team = models.ForeignKey(
        "teams.Team",
        on_delete=models.PROTECT,
        related_name="bans",
    )

    disbanded = models.BooleanField(default=False)

    def __str__(self):
        return f"{self.team} - {self.status}"


class Warning(models.Model):

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="warnings",
    )

    team = models.ForeignKey(
        "teams.Team",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="warnings",
    )

    issued_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="+",
    )

    reason = models.TextField(max_length=500)

    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-pk"]

        constraints = [
            models.CheckConstraint(
                condition=(
                    Q(user__isnull=False, team__isnull=True)
                    | Q(user__isnull=True, team__isnull=False)
                ),
                name="warning_exactly_one_target",
            ),
        ]

    def __str__(self):
        return str(self.user or self.team)