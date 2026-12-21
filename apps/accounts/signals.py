from django.conf import settings
from django.contrib.auth.models import Group
from django.db.models.signals import m2m_changed, post_save
from django.dispatch import receiver

from .models import Profile, User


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

@receiver(m2m_changed, sender=User.groups.through)
def separate_player_membership(sender, instance, action, reverse, pk_set, using, **kwargs):
    """Enforce the same rule for user.groups and group.user_set, including bulk additions."""
    if action != "post_add" or not pk_set:
        return
    ids = pk_set if reverse else [instance.pk]
    memberships = sender.objects.using(using).filter(user_id__in=ids)
    staff = memberships.filter(group__name__in=["Moderator", "Organizers"]).values("user_id")
    memberships.filter(group__name="Player", user_id__in=staff).delete()
    if not reverse:
        instance.__dict__.pop("_dashboard_groups", None)
        instance.__dict__.pop("_dashboard_role", None)
