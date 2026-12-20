import re
from io import BytesIO
from urllib.parse import urlsplit
from uuid import uuid4

import pycountry
from django import forms
from django.core.files.base import ContentFile
from PIL import Image, ImageOps

from .models import Profile
from apps.notifications.forms import NotificationPreferencesForm
from apps.notifications.services.in_app import get_preferences

COUNTRY_CHOICES = [("", "Select your country")] + sorted(
    [(country.name, country.name) for country in pycountry.countries],
    key=lambda choice: choice[1],
)


def prepare_image(upload, max_mb, dimensions):
    if not upload:
        return None

    max_size = max_mb * 1024 * 1024

    if upload.size > max_size:
        raise forms.ValidationError(
            f"Image must not exceed {max_mb} MB."
        )

    try:
        upload.seek(0)

        with Image.open(upload) as source:
            if source.format not in {"JPEG", "PNG", "WEBP"}:
                raise forms.ValidationError(
                    "Only JPG, PNG and WebP images are allowed."
                )

            if getattr(source, "n_frames", 1) != 1:
                raise forms.ValidationError(
                    "Animated images are not supported."
                )

            if source.width * source.height > 20_000_000:
                raise forms.ValidationError(
                    "Image resolution is too large."
                )

            image = ImageOps.exif_transpose(source)

            image.thumbnail(
                dimensions,
                Image.Resampling.LANCZOS,
            )

            has_alpha = (
                "A" in image.getbands()
                or "transparency" in image.info
            )

            image = image.convert(
                "RGBA" if has_alpha else "RGB"
            )

            buffer = BytesIO()

            image.save(
                buffer,
                format="WEBP",
                quality=88,
            )

    except (
        OSError,
        ValueError,
        SyntaxError,
        Image.DecompressionBombError,
    ):
        raise forms.ValidationError(
            "Please upload a valid image."
        )

    if buffer.tell() > max_size:
        raise forms.ValidationError(
            "The processed image is too large."
        )

    return ContentFile(
        buffer.getvalue(),
        name=f"{uuid4().hex}.webp",
    )


class ProfileEditForm(NotificationPreferencesForm):
    first_name = forms.CharField(
        min_length=2,
        max_length=30,
        widget=forms.TextInput(attrs={
            "placeholder": "First name",
            "autocomplete": "given-name",
        }),
    )

    last_name = forms.CharField(
        min_length=2,
        max_length=30,
        widget=forms.TextInput(attrs={
            "placeholder": "Last name",
            "autocomplete": "family-name",
        }),
    )

    country = forms.ChoiceField(
        required=False,
        choices=COUNTRY_CHOICES,
    )

    bio = forms.CharField(
        required=False,
        max_length=500,
        label="Biography",
        widget=forms.Textarea(attrs={
            "rows": 4,
            "placeholder": "Tell us about yourself...",
            "id": "id_profile_bio",
        }),
    )

    gaming_name = forms.CharField(
        required=False,
        min_length=3,
        max_length=50,
        widget=forms.TextInput(attrs={
            "placeholder": "Your gaming identity",
        }),
    )

    discord_username = forms.CharField(
        required=False,
        max_length=100,
        widget=forms.TextInput(attrs={
            "placeholder": "Your Discord username",
        }),
    )

    steam_profile = forms.URLField(
        required=False,
        max_length=255,
        assume_scheme="https",
        widget=forms.URLInput(attrs={
            "placeholder": "https://steamcommunity.com/id/...",
        }),
    )

    avatar_logo = forms.ChoiceField(choices=Profile.LOGOS, required=False)
    avatar = forms.FileField(
        required=False,
        label="Profile picture",
        widget=forms.FileInput(attrs={
            "accept": "image/jpeg,image/png,image/webp",
            "id": "id_profile_avatar",
        }),
    )

    cover_image = forms.FileField(
        required=False,
        widget=forms.FileInput(attrs={
            "accept": "image/jpeg,image/png,image/webp",
            "id": "id_profile_cover",
        }),
    )

    remove_avatar = forms.BooleanField(
        required=False,
        label="Remove current avatar",
    )

    remove_cover = forms.BooleanField(
        required=False,
        label="Remove current cover image",
    )

    public_profile = forms.BooleanField(
        required=False,
        label="Make my player profile public",
    )

    def __init__(self, *args, user, profile, card=None, **kwargs):
        self.user = user
        self.profile = profile

        initial = {
            "first_name": user.first_name,
            "last_name": user.last_name,
            "country": profile.country,
            "bio": profile.bio,
            "gaming_name": profile.gaming_name,
            "avatar_logo": "" if profile.avatar else profile.avatar_logo,
            "discord_username": profile.discord_username,
            "steam_profile": profile.steam_profile,
            "public_profile": bool(card and card.public),
        }

        preferences = get_preferences(user)
        initial.update(
            {
                "in_app_enabled": (
                    preferences.in_app_enabled
                    if preferences is not None
                    else True
                ),
                "email_enabled": (
                    preferences.email_enabled
                    if preferences is not None
                    else True
                ),
                "preferences_present": True,
            }
        )

        initial.update(kwargs.pop("initial", {}))

        super().__init__(*args, initial=initial, **kwargs)

        choices = list(COUNTRY_CHOICES)

        # Preserve existing country values from older accounts.
        if profile.country and profile.country not in dict(choices):
            choices.append((profile.country, profile.country))

        self.fields["country"].choices = choices

        for field in self.fields.values():
            widget = field.widget

            if isinstance(widget, forms.CheckboxInput):
                css_class = "form-check-input"

            elif isinstance(widget, forms.Select):
                css_class = "form-select"

            else:
                css_class = "form-control"

            widget.attrs["class"] = css_class

    def clean_steam_profile(self):
        value = self.cleaned_data["steam_profile"]

        if not value:
            return ""

        parsed = urlsplit(value)

        valid_path = re.fullmatch(
            r"/(?:id/[A-Za-z0-9_-]{1,64}|profiles/[0-9]{17})/?",
            parsed.path,
        )

        if (
            parsed.scheme != "https"
            or parsed.netloc.lower() not in {
                "steamcommunity.com",
                "www.steamcommunity.com",
            }
            or not valid_path
            or parsed.query
            or parsed.fragment
        ):
            raise forms.ValidationError(
                "Enter a valid Steam Community profile URL."
            )

        return value

    def clean_avatar(self):
        return prepare_image(
            self.cleaned_data.get("avatar"),
            max_mb=2,
            dimensions=(1024, 1024),
        )

    def clean_cover_image(self):
        return prepare_image(
            self.cleaned_data.get("cover_image"),
            max_mb=5,
            dimensions=(2400, 1400),
        )

    def clean(self):
        cleaned_data = super().clean()

        if (
            cleaned_data.get("avatar")
            and cleaned_data.get("remove_avatar")
        ):
            self.add_error(
                "avatar",
                "Choose either upload or remove.",
            )

        if (
            cleaned_data.get("cover_image")
            and cleaned_data.get("remove_cover")
        ):
            self.add_error(
                "cover_image",
                "Choose either upload or remove.",
            )

        return cleaned_data

    def save(self):
        data = self.cleaned_data

        self.user.first_name = data["first_name"]
        self.user.last_name = data["last_name"]

        self.user.save(
            update_fields=["first_name", "last_name"]
        )

        fields = [
            "country",
            "bio",
            "gaming_name",
            "discord_username",
            "steam_profile",
        ]

        for field in fields:
            setattr(self.profile, field, data[field])

        if data.get("avatar"):
            self.profile.avatar = data["avatar"]
            self.profile.avatar_logo = "default"
        elif data["remove_avatar"] or data.get("avatar_logo"):
            self.profile.avatar = ""
            self.profile.avatar_logo = "default" if data["remove_avatar"] else data["avatar_logo"]

        if data["remove_cover"] or data.get("cover_image"):
            self.profile.season_art = ""

        if data["remove_cover"]:
            self.profile.cover_image = ""

        elif data.get("cover_image"):
            self.profile.cover_image = data["cover_image"]

        self.profile.save()

        return self.profile