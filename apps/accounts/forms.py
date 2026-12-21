from django import forms
from django.conf import settings
from django.contrib.auth.forms import UserCreationForm, UsernameField
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db import transaction
from django.utils import timezone

from .models import OrganizerApplication, Profile, User


class RegisterForm(UserCreationForm):
    avatar_logo = forms.ChoiceField(choices=Profile.LOGOS, required=False, initial="default")
    avatar = forms.FileField(required=False, widget=forms.FileInput(attrs={
        "accept": "image/jpeg,image/png,image/webp", "class": "form-control",
    }))

    def clean_avatar(self):
        from .profile_forms import prepare_image
        return prepare_image(self.cleaned_data.get("avatar"), max_mb=2, dimensions=(1024, 1024))

    first_name = forms.CharField(min_length=2, max_length=30)
    last_name = forms.CharField(min_length=2, max_length=30)

    username = UsernameField(
        min_length=3,
        max_length=30,
        validators=[UnicodeUsernameValidator()],
    )

    email = forms.EmailField(max_length=254)

    date_of_birth = forms.DateField(
        input_formats=["%Y-%m-%d"],
        widget=forms.DateInput(
            format="%Y-%m-%d",
            attrs={"type": "date"},
        ),
    )

    accept_terms = forms.BooleanField(
        label="I agree to the Terms and Conditions and Privacy Policy.",
        error_messages={
            "required": "You must accept the Terms and Conditions."
        },
    )

    class Meta:
        model = User

        fields = [  # noqa: RUF012
            "first_name",
            "last_name",
            "username",
            "email",
            "date_of_birth",
            "password1",
            "password2",
            "accept_terms",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        attributes = {
            "first_name": {
                "placeholder": "First name",
                "autocomplete": "given-name",
            },
            "last_name": {
                "placeholder": "Last name",
                "autocomplete": "family-name",
            },
            "username": {
                "placeholder": "Choose your username",
                "autocomplete": "username",
                "spellcheck": "false",
            },
            "email": {
                "placeholder": "you@example.com",
                "autocomplete": "email",
            },
            "date_of_birth": {
                "autocomplete": "bday",
                "max": timezone.localdate().isoformat(),
            },
            "password1": {
                "placeholder": "Create your password",
                "autocomplete": "new-password",
                "minlength": 8,
            },
            "password2": {
                "placeholder": "Confirm your password",
                "autocomplete": "new-password",
                "minlength": 8,
            },
        }

        for name in ("first_name", "last_name", "username"):
            self.fields[name].error_messages["min_length"] = "Use at least %(limit_value)d characters."

        attributes["username"]["aria-describedby"] = "usernameFeedback"
        attributes["password2"]["aria-describedby"] = "passwordMatchFeedback"
        self.fields["avatar"].widget.attrs["aria-describedby"] = "uploadHint uploadError"

        for field_name, attrs in attributes.items():
            self.fields[field_name].widget.attrs.update({
                "class": "form-control",
                **attrs,
            })

        self.fields["accept_terms"].widget.attrs.update({
            "class": "form-check-input",
        })

    def clean_username(self):
        username = self.cleaned_data["username"].strip()

        if User.objects.filter(username__iexact=username).exists():
            raise forms.ValidationError(
                "This username is already taken."
            )

        return username

    def clean_email(self):
        email = self.cleaned_data["email"].strip().lower()

        if User.objects.filter(email__iexact=email).exists():
            raise forms.ValidationError(
                "An account with this email already exists."
            )

        return email

    def clean_date_of_birth(self):
        date_of_birth = self.cleaned_data["date_of_birth"]

        if date_of_birth > timezone.localdate():
            raise forms.ValidationError(
                "Date of birth cannot be in the future."
            )

        return date_of_birth

    @transaction.atomic
    def save(self, commit=True):
        user = super().save(commit=False)

        # Prevent login until email verification succeeds.
        user.is_active = False

        if commit:
            user.save()

            Profile.objects.update_or_create(
                user=user,
                defaults={
                    "date_of_birth": self.cleaned_data["date_of_birth"],
                    "avatar": self.cleaned_data.get("avatar") or "",
                    "avatar_logo": ("default" if self.cleaned_data.get("avatar")
                                    else self.cleaned_data.get("avatar_logo") or "default"),
                },
            )

        return user


class OrganizerApplicationForm(forms.ModelForm):
    class Meta:
        model = OrganizerApplication
        fields = ["reason", "experience"]  # noqa: RUF012

        widgets = {  # noqa: RUF012
            "reason": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 5,
                "placeholder": "Describe your motivation...",
                "maxlength": 1000,
            }),
            "experience": forms.Textarea(attrs={
                "class": "form-control",
                "rows": 5,
                "placeholder": "Describe your previous experience...",
                "maxlength": 1000,
            }),
        }

    def clean_reason(self):
        reason = self.cleaned_data["reason"].strip()

        if not reason:
            raise forms.ValidationError(
                "Please provide a reason for applying."
            )

        return reason


class OrganizerReviewForm(forms.Form):
    decision = forms.ChoiceField(
        choices=[
            (OrganizerApplication.Status.APPROVED, "Approve"),
            (OrganizerApplication.Status.REJECTED, "Reject"),
        ]
    )

    admin_note = forms.CharField(
        label="Administrator feedback",
        max_length=1000,
        required=False,
        widget=forms.Textarea(attrs={
            "class": "vLargeTextField",
            "rows": 5,
            "placeholder": "Enter your review feedback...",
        }),
    )

    def clean(self):
        cleaned_data = super().clean()

        decision = cleaned_data.get("decision")
        admin_note = cleaned_data.get("admin_note", "")

        if (
            decision == OrganizerApplication.Status.REJECTED
            and not admin_note
        ):
            self.add_error(
                "admin_note",
                "A rejection reason is required.",
            )

        return cleaned_data


class OTPVerificationForm(forms.Form):
    code = forms.RegexField(
        regex=rf"^[0-9]{{{settings.OTP_LENGTH}}}$",
        min_length=settings.OTP_LENGTH,
        max_length=settings.OTP_LENGTH,
        error_messages={
            "invalid": "Enter the six-digit verification code.",
        },
        widget=forms.TextInput(attrs={
            "class": "form-control otp-input",
            "inputmode": "numeric",
            "autocomplete": "one-time-code",
            "placeholder": "000000",
            "autofocus": True,
        }),
    )