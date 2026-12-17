from asgiref.sync import sync_to_async
from django.contrib.auth import get_user_model
from django.contrib.auth.backends import ModelBackend
from django.db.models import Q

User = get_user_model()


def find_user(identifier):
    identifier = identifier.strip()

    users = list(
        User.objects.filter(
            Q(username__iexact=identifier)
            | Q(email__iexact=identifier)
        )[:2]
    )

    return users[0] if len(users) == 1 else None


class UsernameOrEmailBackend(ModelBackend):
    def authenticate(
        self,
        request,
        username=None,
        password=None,
        **kwargs,
    ):
        from apps.moderation.services import active_user_ban

        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)

        if not username or password is None:
            return None

        user = find_user(username)

        if user is None:
            User().set_password(password)
            return None

        if not user.check_password(password):
            return None

        ban = active_user_ban(user)

        if ban:
            if request is not None:
                request.gamearena_ban = ban

            return None

        if self.user_can_authenticate(user):
            return user

        return None

    def user_can_authenticate(self, user):
        from apps.moderation.services import active_user_ban

        return (
            super().user_can_authenticate(user)
            and not active_user_ban(user)
        )

    async def aauthenticate(self, request, **kwargs):
        return await sync_to_async(
            self.authenticate,
            thread_sensitive=True,
        )(request, **kwargs)

    async def aget_user(self, user_id):
        return await sync_to_async(
            self.get_user,
            thread_sensitive=True,
        )(user_id)

    def get_all_permissions(self, user_obj, obj=None):

        permissions = set(
            super().get_all_permissions(user_obj, obj)
        )

        if (
            obj is not None
            or user_obj.is_anonymous
            or not user_obj.is_active
            or user_obj.is_superuser
        ):
            return permissions

        overrides = getattr(user_obj, "_dashboard_overrides", None)
        if overrides is None:
            overrides = user_obj.permission_overrides.values_list(
                "permission__content_type__app_label", "permission__codename", "effect",
            )

        for app_label, codename, effect in overrides:

            permission = f"{app_label}.{codename}"

            if effect == "deny":
                permissions.discard(permission)

            elif effect == "allow":
                permissions.add(permission)

        return permissions

    async def aget_all_permissions(self, user_obj, obj=None):

        return await sync_to_async(
            self.get_all_permissions,
            thread_sensitive=True,
        )(user_obj, obj)