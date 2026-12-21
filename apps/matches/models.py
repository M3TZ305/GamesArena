from django.db import models


class ArchivedMatch(models.Model):
    """A season bracket outcome, never a submitted score or a moderator approval."""

    tournament = models.ForeignKey("tournaments.Tournament", on_delete=models.CASCADE)
    stage = models.PositiveSmallIntegerField()
    slot = models.PositiveSmallIntegerField()
    winner = models.ForeignKey("tournaments.TournamentRegistration", on_delete=models.CASCADE, related_name="+")
    loser = models.ForeignKey("tournaments.TournamentRegistration", on_delete=models.CASCADE, related_name="+")

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["tournament", "stage", "slot"], name="unique_archive_round"),
            models.CheckConstraint(condition=~models.Q(winner=models.F("loser")), name="distinct_archive_sides"),
        ]
