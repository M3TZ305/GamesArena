from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.urls import reverse

from apps.arena import check_image, unique_slug
from .catalog import MODES, SOURCES


class Game(models.Model):
    class Genre(models.TextChoices):
        BATTLE = "battle", "Battle Royale"
        HERO = "hero", "Hero Shooter"
        TACTICAL = "tactical", "Tactical"
        SPORTS = "sports", "Sports"
        MOBA = "moba", "MOBA"
        FIGHTING = "fighting", "Fighting"

    class Platform(models.TextChoices):
        PC = "pc", "PC"
        CONSOLE = "console", "Console"
        CROSS = "cross", "Cross-platform"

    saved_by = models.ManyToManyField(settings.AUTH_USER_MODEL, related_name="saved_games", blank=True)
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

    def clean(self):
        if (self.slug == "fortnite" or self.name.casefold() == "fortnite") and self.team_size not in MODES["fortnite"]:
            raise ValidationError({"team_size": "Choose Duo (2 players) or Squad (4 players)."})
        if self.pk and self.modes.exists() and not self.modes.filter(team_size=self.team_size, is_active=True).exists():
            raise ValidationError({"team_size": "Choose an active roster size."})

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = unique_slug(self, self.name)
        super().save(*args, **kwargs)

    @property
    def devices(self):
        platforms = {
            "fortnite": ["PC", "PlayStation", "Xbox", "Mobile", "Switch"],
            "overwatch": ["PC", "PlayStation", "Xbox", "Switch"],
            "rocket-league": ["PC", "PlayStation", "Xbox", "Switch"],
            "tekken-8": ["PC", "PlayStation", "Xbox"],
        }
        return platforms.get(self.slug, ["PlayStation", "Xbox"] if self.platform == "console" else ["PC"])

    @property
    def art(self):
        if self.slug in SOURCES:
            extension = {"rocket-league": "webp"}.get(self.slug, "jpeg")
            return f"games/art/{self.slug}.{extension}"

    @property
    def responsive_art(self):
        # Only list real publisher exports of the same composition.
        return {
            "valorant": (960, "games/art/valorant-hd.jpeg", 3840),
            "rocket-league": (1280, "games/art/rocket-league-hd.webp", 1920),
            "ea-sports-fc": (616, "games/art/ea-sports-fc-hd.jpeg", 1232),
        }.get(self.slug)

    @property
    def official_site(self):
        if self.slug in SOURCES:
            return SOURCES[self.slug][0]

    def get_absolute_url(self):
        return reverse("games:detail", args=[self.slug])

    def __str__(self):
        return self.name


class GameMode(models.Model):
    game = models.ForeignKey(Game, related_name="modes", on_delete=models.CASCADE)
    name = models.CharField(max_length=32)
    team_size = models.PositiveSmallIntegerField(validators=[MinValueValidator(1), MaxValueValidator(12)])
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["team_size"]
        constraints = [models.UniqueConstraint(fields=["game", "team_size"], name="game_roster_size")]

    def clean(self):
        if self.game_id and self.game.slug == "fortnite" and MODES["fortnite"].get(self.team_size) != self.name:
            raise ValidationError("Choose Duo (2 players) or Squad (4 players).")
        if self.pk and (self.teams.exists() or self.events.exists()):
            if not type(self).objects.filter(pk=self.pk, game_id=self.game_id, team_size=self.team_size).exists():
                raise ValidationError("Used modes cannot change game or size.")

    def __str__(self):
        return f"{self.game} / {self.name}"


class GameRole(models.Model):
    game = models.ForeignKey(
        Game,
        related_name="roles",
        on_delete=models.CASCADE,
    )
    name = models.CharField(max_length=40)
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["game", "name"],
                name="game_role_name",
            ),
        ]

    def __str__(self):
        return self.name


class PlayerGameProfile(models.Model):
    SKILLS = [(s, s) for s in ("Beginner", "Intermediate", "Advanced", "Competitive")]
    PLATFORMS = [(s, s) for s in ("PC", "PlayStation", "Xbox", "Mobile", "Switch")]
    REGIONS = [(s, s) for s in ("KSA", "GCC", "MENA", "Europe", "Americas", "Asia", "Other")]
    user = models.ForeignKey(settings.AUTH_USER_MODEL, related_name="game_profiles", on_delete=models.CASCADE)
    game = models.ForeignKey(Game, related_name="players", on_delete=models.CASCADE)
    rank = models.CharField(max_length=32, blank=True)
    specialty = models.CharField(max_length=60, blank=True)
    alias = models.CharField(max_length=40)
    roles = models.ManyToManyField(GameRole, blank=True)
    preferred_mode = models.ForeignKey(GameMode, null=True, blank=True, on_delete=models.SET_NULL)
    platform = models.CharField(max_length=16, choices=PLATFORMS)
    skill = models.CharField(max_length=20, choices=SKILLS)
    region = models.CharField(max_length=16, choices=REGIONS)
    language = models.CharField(max_length=32)
    goal = models.CharField(max_length=16, blank=True, choices=[
        ("casual", "Casual"), ("competitive", "Competitive"), ("events", "Tournament focused")])
    availability = models.CharField(max_length=80)
    looking = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["user", "game"], name="player_game_profile")]

    def __str__(self):
        return self.alias
