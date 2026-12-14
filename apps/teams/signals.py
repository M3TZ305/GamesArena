from django.db.models.signals import post_save, pre_save
from django.dispatch import receiver

from apps.tournaments.models import Tournament, TournamentRegistration
from .models import TeamReadiness


@receiver(pre_save, sender=TournamentRegistration)
def previous_status(sender, instance, raw, **kwargs):
    if not raw and instance.pk:
        instance.previous = sender.objects.filter(pk=instance.pk).values_list("status", flat=True).first()


@receiver(post_save, sender=TournamentRegistration)
def record_entry(sender, instance, raw, **kwargs):
    if raw:
        return
    if instance.status != "accepted":
        instance.ready_checks.filter(current=True).update(current=False)
        return
    if getattr(instance, "previous", None) == "accepted":
        return
    players = instance.team.roster.select_related("user", "role").order_by("pk")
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
    if created:
        return
    checks = TeamReadiness.objects.filter(entry__tournament=instance, current=True)
    if instance.status in ("open", "closed"):
        checks = checks.exclude(starts=instance.start_date, ends=instance.end_date)
    checks.update(current=False)
