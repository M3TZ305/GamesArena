from django import forms

from .models import Notification, NotificationPreference
from .services.in_app import validate_notification_url


class NotificationPreferencesForm(forms.Form):
    in_app_enabled = forms.BooleanField(
        required=False,
        initial=True,
        label="In-app notifications",
    )

    email_enabled = forms.BooleanField(
        required=False,
        initial=True,
        label="Email notifications",
    )

    preferences_present = forms.BooleanField(
        required=False,
        initial=True,
        widget=forms.HiddenInput,
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        from .channels import TOPICS
        from .services.in_app import get_preferences
        user = getattr(self, "user", None)
        pref = get_preferences(user) if user else None
        self.channel_rows = []
        for name, (label, description) in TOPICS.items():
            row = [label, description]
            for channel in ("app", "email"):
                key = name + "_" + channel
                default = channel == "app" or name not in {"achievement", "friendly"}
                initial = pref.channels.get(name, {}).get(channel, default) if pref else default
                self.fields[key] = forms.BooleanField(required=False, initial=initial,
                    widget=forms.CheckboxInput(attrs={"aria-label": label + " " + channel,
                        "data-channel-default": str(int(default))}))
                row.append(self[key])
            self.channel_rows.append(row)

    def save_notification_preferences(self, user):
        if not self.cleaned_data.get("preferences_present"):
            return

        from .channels import TOPICS
        settings = {}
        if self.data.get("channel_matrix"):
            settings["channels"] = {name: {ch: self.cleaned_data[name + "_" + ch]
                for ch in ("app", "email")} for name in TOPICS}
        preferences, _ = (
            NotificationPreference.objects.update_or_create(
                user=user,
                defaults={
                    **settings,
                    "in_app_enabled": self.cleaned_data["in_app_enabled"],
                    "email_enabled": self.cleaned_data["email_enabled"],
                },
            )
        )

        return preferences


class NotificationAdminForm(forms.ModelForm):
    class Meta:
        model = Notification
        fields = "__all__"

    def clean_url(self):
        return validate_notification_url(
            self.cleaned_data.get("url", "")
        )