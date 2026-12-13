from django.conf import settings
from django.contrib.auth.models import Group
from django.db.models.signals import post_save
from django.dispatch import receiver

from .models import Profile


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def setup_new_user(sender, instance, created, raw=False, **kwargs):

    if raw or not created:
        return

    # Create the user profile
    Profile.objects.get_or_create(user=instance)

    # Assign the default Player group
    player_group, _ = Group.objects.get_or_create(
        name="Player"
    )

    instance.groups.add(player_group)