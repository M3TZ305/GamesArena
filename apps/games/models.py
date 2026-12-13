from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

from apps.arena import check_image, unique_slug
from .catalog import SOURCES


class Game(models.Model):
    class Genre(models.TextChoices):
        TACTICAL = "tactical", "Tactical"
        SPORTS = "sports", "Sports"
        MOBA = "moba", "MOBA"
        FIGHTING = "fighting", "Fighting"

    class Platform(models.TextChoices):
        PC = "pc", "PC"
        CONSOLE = "console", "Console"
        CROSS = "cross", "Cross-platform"

    name = models.CharField(max_length=70, unique=True)
    slug = models.SlugField(max_length=90, unique=True, editable=False)
    description = models.TextField(max_length=600)
    category = models.CharField(max_length=16, choices=Genre)
    platform = models.CharField(max_length=12, choices=Platform)
    team_size = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(12)])
    cover = models.ImageField(upload_to="games/", blank=True, validators=[check_image])
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["id"]
        constraints = [models.UniqueConstraint(models.functions.Lower("name"), name="unique_game_name")]

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.name)
        super().save(*args, **kwargs)

    @property
    def art(self):
        if self.slug in SOURCES:
            extension = "webp" if self.slug == "rocket-league" else "jpeg"
            return f"games/art/{self.slug}.{extension}"

    @property
    def official_site(self):
        if self.slug in SOURCES:
            return SOURCES[self.slug][0]

    def get_absolute_url(self):
        return reverse("games:detail", args=[self.slug])

    def __str__(self):
        return self.name
