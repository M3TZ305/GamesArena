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

    gaming_name = models.CharField(
        max_length=50,
        blank=True,
    )

    avatar = models.ImageField(
        upload_to="profiles/avatars/",
        blank=True,
    )

    cover_image = models.ImageField(
        upload_to="profiles/covers/",
        blank=True,
    )

    date_of_birth = models.DateField(
        null=True,
        blank=True,
    )

    country = models.CharField(
        max_length=50,
        blank=True,
    )

    bio = models.TextField(
        max_length=500,
        blank=True,
    )

    discord_username = models.CharField(
        max_length=50,
        blank=True,
    )

    steam_profile = models.URLField(
    max_length=255,
    blank=True,
    )

    def __str__(self):
        return self.gaming_name or self.user.username