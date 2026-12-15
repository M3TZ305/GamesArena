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

    def save_notification_preferences(self, user):
        if not self.cleaned_data.get("preferences_present"):
            return

        preferences, _ = (
            NotificationPreference.objects.update_or_create(
                user=user,
                defaults={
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