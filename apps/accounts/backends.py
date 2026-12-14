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
        if username is None:
            username = kwargs.get(User.USERNAME_FIELD)

        if not username or password is None:
            return None

        user = find_user(username)

        if user is None:
            User().set_password(password)
            return None

        if (
            user.check_password(password)
            and self.user_can_authenticate(user)
        ):
            return user

        return None