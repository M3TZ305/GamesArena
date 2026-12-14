from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
)

from .backends import find_user
from .models import User
from .otp_services import pending_verification


class LoginForm(AuthenticationForm):
    username = forms.CharField(
        label="Username or Email",
        max_length=254,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter your username or email",
            "autocomplete": "username",
            "autofocus": True,
            "spellcheck": "false",
        }),
    )

    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "placeholder": "Enter your password",
            "autocomplete": "current-password",
        }),
    )

    remember_me = forms.BooleanField(
        required=False,
        label="Remember me",
        widget=forms.CheckboxInput(attrs={
            "class": "form-check-input",
        }),
    )

    error_messages = {
        "invalid_login": "Invalid username, email or password.",
        "inactive": "Invalid username, email or password.",
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["username"].max_length = 254
        self.fields["username"].widget.attrs["maxlength"] = 254


class GameArenaPasswordResetForm(PasswordResetForm):
    email = forms.EmailField(
        label="Email Address",
        max_length=254,
        widget=forms.EmailInput(attrs={
            "class": "form-control",
            "placeholder": "Enter your account email",
            "autocomplete": "email",
            "autofocus": True,
        }),
    )

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


def configure_new_password_fields(form):
    fields = {
        "new_password1": {
            "id": "id_password1",
            "placeholder": "Enter your new password",
            "autocomplete": "new-password",
        },
        "new_password2": {
            "id": "id_password2",
            "placeholder": "Confirm your new password",
            "autocomplete": "new-password",
        },
    }

    for name, attrs in fields.items():
        form.fields[name].widget.attrs.update({
            "class": "form-control",
            "minlength": 8,
            **attrs,
        })


class GameArenaSetPasswordForm(SetPasswordForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        configure_new_password_fields(self)


class GameArenaPasswordChangeForm(PasswordChangeForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["old_password"].widget.attrs.update({
            "class": "form-control",
            "placeholder": "Enter your current password",
            "autocomplete": "current-password",
        })

        configure_new_password_fields(self)


class RegistrationRecoveryForm(forms.Form):
    username = forms.CharField(
        label="Username or Email",
        max_length=254,
        widget=forms.TextInput(attrs={
            "class": "form-control",
            "placeholder": "Enter your username or email",
            "autocomplete": "username",
            "autofocus": True,
        }),
    )

    password = forms.CharField(
        label="Password",
        strip=False,
        widget=forms.PasswordInput(attrs={
            "class": "form-control",
            "placeholder": "Enter your registration password",
            "autocomplete": "current-password",
        }),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.user = None

    def clean(self):
        cleaned_data = super().clean()

        identifier = cleaned_data.get("username")
        password = cleaned_data.get("password")

        if not identifier or not password:
            return cleaned_data

        user = find_user(identifier)

        if user is None:
            User().set_password(password)

        if (
            user is None
            or not user.check_password(password)
            or user.is_active
            or not pending_verification(user)
        ):
            raise forms.ValidationError(
                "Unable to resume registration with these credentials."
            )

        self.user = user

        return cleaned_data

    def get_user(self):
        return self.user