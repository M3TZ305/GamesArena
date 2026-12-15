from django.db.models.signals import post_save, pre_save, post_delete
from django.dispatch import receiver

from apps.notifications.services.events import (
    notify_tournament_participants,
)
from apps.tournaments.models import Tournament, TournamentRegistration
from django.utils import timezone
from .models import CareerEvent, TeamMembership, TeamReadiness, TournamentRoster


@receiver(pre_save, sender=TournamentRegistration)
def previous_status(sender, instance, raw, **kwargs):
    if not raw and instance.pk:
        instance.previous = sender.objects.filter(pk=instance.pk).values_list("status", flat=True).first()


@receiver(post_save, sender=TournamentRegistration)
def record_entry(sender, instance, raw, **kwargs):
    if raw:
        return
    if getattr(instance, "selection", None):
        instance.lineup.all().delete()
        TournamentRoster.objects.bulk_create([
            TournamentRoster(entry=instance, player_id=m.user_id, role=m.role.name if m.role else "",
                             captain=m.user_id == instance.team.captain_id, approved_at=timezone.now())
            for m in instance.selection
        ])
    if instance.status != "accepted":
        instance.ready_checks.filter(current=True).update(current=False)
        return
    if getattr(instance, "previous", None) == "accepted":
        return
    players = instance.team.roster.select_related("user", "role").order_by("pk")
    if getattr(instance, "previous", None) in ("pending", "waitlist") and instance.lineup.exists():
        instance.lineup.update(approved_at=instance.reviewed_at or timezone.now())
        instance.team.activity.create(message=f"Accepted into {instance.tournament}.", private=True)
        return
    players = players[:instance.tournament.capacity]
    # A re-accepted entry may have a different lineup after withdrawal.
    instance.lineup.all().delete()
    approved = instance.reviewed_at or timezone.now()
    TournamentRoster.objects.bulk_create([
        TournamentRoster(entry=instance, player_id=m.user_id, role=m.role.name if m.role else "",
                         captain=m.user_id == instance.team.captain_id, approved_at=approved)
        for m in players
    ])
    roster = ", ".join(f"{m.user.username} ({m.role or 'Flex'})" for m in players)
    instance.team.activity.create(message=f"Accepted into {instance.tournament}. Lineup: {roster}", private=True)


@receiver(pre_save, sender=Tournament)
def previous_winner(sender, instance, raw, **kwargs):
    if not raw and instance.pk and instance.winner_id:
        instance.old_winner = sender.objects.filter(pk=instance.pk, status="completed").values_list(
            "winner_id", flat=True).first()


@receiver(post_save, sender=Tournament)
def retire_checks(sender, instance, raw, created, **kwargs):
    if raw:
        return
    if instance.status == "completed" and instance.winner_id and getattr(instance, "old_winner", None) != instance.winner_id:
        instance.winner.activity.create(message=f"Won {instance.title}.")
        if not created and not instance.season_key:
            notify_tournament_participants(
                instance,
                "Tournament Results Announced",
                (
                    f"{instance.title} has concluded. "
                    f"Congratulations to {instance.winner.name} "
                    "for winning the championship!"
                ),
            )
    if created:
        return
    checks = TeamReadiness.objects.filter(entry__tournament=instance, current=True)
    if instance.status in ("open", "closed"):
        checks = checks.exclude(starts=instance.start_date, ends=instance.end_date)
    checks.update(current=False)


@receiver(post_delete, sender=TeamMembership)
def remember_departure(sender, instance, origin, **kwargs):
    if isinstance(origin, TeamMembership) or getattr(origin, "model", None) is TeamMembership:
        CareerEvent.objects.create(player_id=instance.user_id, team=instance.team,
                                   team_name=instance.team.name, action="left", joined=instance.joined_at)
