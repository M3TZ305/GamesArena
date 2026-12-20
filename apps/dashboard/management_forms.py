from django import forms
from django.contrib.auth.models import Group, Permission
from django.utils import timezone

from apps.accounts.forms import RegisterForm
from apps.accounts.models import User
from apps.dashboard.models import PlatformSettings
from apps.teams.models import Team
from apps.tournaments.models import Tournament

from .forms import ManagementFormMixin
from .services.platform import get_platform_settings


class ReasonForm(ManagementFormMixin, forms.Form):

    reason = forms.CharField(
        min_length=3,
        max_length=500,
        widget=forms.Textarea(attrs={"rows": 4}),
    )


class BanForm(ReasonForm):

    duration = forms.ChoiceField()

    expires_at = forms.DateTimeField(
        required=False,
        widget=forms.DateTimeInput(
            attrs={"type": "datetime-local"}
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        platform = get_platform_settings()

        choices = [
            (
                "default",
                f"Default ({platform.default_ban_days} days)",
            ),
            ("24h", "24 hours"),
            ("7d", "7 days"),
            ("30d", "30 days"),
        ]

        if platform.custom_bans_enabled:
            choices.append(("custom", "Custom expiration"))

        if platform.permanent_bans_enabled:
            choices.append(("permanent", "Permanent"))

        self.fields["duration"].choices = choices
        self.fields["duration"].initial = "default"

        self.fields["duration"].widget.attrs["class"] = "form-select"

    def clean(self):
        cleaned = super().clean()

        if cleaned.get("duration") == "custom":
            expires = cleaned.get("expires_at")

            if not expires or expires <= timezone.now():
                self.add_error(
                    "expires_at",
                    "Choose a future expiration date.",
                )

        return cleaned


class CreateUserForm(ManagementFormMixin, RegisterForm):

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields.pop("accept_terms", None)


class UserEditForm(ManagementFormMixin, forms.ModelForm):

    class Meta:
        model = User
        fields = [
            "first_name",
            "last_name",
        ]


class UserGroupsForm(ManagementFormMixin, forms.ModelForm):

    class Meta:
        model = User
        fields = ["groups"]

        widgets = {
            "groups": forms.SelectMultiple(
                attrs={"size": 6}
            ),
        }


class GroupForm(ManagementFormMixin, forms.ModelForm):

    class Meta:
        model = Group
        fields = ["name", "permissions"]

        widgets = {
            "permissions": forms.SelectMultiple(
                attrs={"size": 15}
            ),
        }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance.name in {
            "Administrator",
            "Moderator",
            "Organizers",
            "Player",
        }:
            self.fields["name"].disabled = True

        self.fields["permissions"].queryset = (
            Permission.objects.select_related(
                "content_type"
            ).order_by(
                "content_type__app_label",
                "codename",
            )
        )


class PermissionOverrideForm(
    ManagementFormMixin,
    forms.Form,
):

    permission = forms.ModelChoiceField(
        queryset=Permission.objects.select_related(
            "content_type"
        ).order_by(
            "content_type__app_label",
            "codename",
        ),
    )

    effect = forms.ChoiceField(
        choices=[
            ("allow", "Allow"),
            ("deny", "Deny"),
            ("inherit", "Inherit group permission"),
        ],
    )


class TeamEditForm(ManagementFormMixin, forms.ModelForm):

    class Meta:
        model = Team
        fields = [
            "name",
            "tag",
            "logo",
            "description",
            "is_recruiting",
        ]


class TeamMemberForm(ReasonForm):

    member = forms.ModelChoiceField(
        queryset=User.objects.none()
    )

    def __init__(self, *args, team, **kwargs):
        super().__init__(*args, **kwargs)

        self.fields["member"].queryset = (
            team.members.exclude(pk=team.captain_id)
        )


class TournamentEditForm(
    ManagementFormMixin,
    forms.ModelForm,
):

    class Meta:
        model = Tournament
        fields = [
            "title",
            "description",
            "rules",
            "banner",
            "featured",
        ]


class TransferOrganizerForm(ReasonForm):

    organizer = forms.ModelChoiceField(
        queryset=User.objects.filter(
            is_active=True,
            groups__name="Organizers",
        ).distinct()
    )


class MatchResultForm(ReasonForm):

    left_score = forms.IntegerField(
        min_value=0,
        max_value=999,
    )

    right_score = forms.IntegerField(
        min_value=0,
        max_value=999,
    )

    def clean(self):
        cleaned = super().clean()

        left = cleaned.get("left_score")
        right = cleaned.get("right_score")

        if left is not None and left == right:
            raise forms.ValidationError(
                "A knockout match must have a winner."
            )

        return cleaned


class AnnouncementForm(ManagementFormMixin, forms.Form):

    audience = forms.ChoiceField(
        choices=[
            ("user", "Individual user"),
            ("players", "All players"),
            ("organizers", "All organizers"),
            ("team", "Team members"),
            ("all", "All active users"),
        ],
    )

    recipient = forms.ModelChoiceField(
        queryset=User.objects.filter(is_active=True),
        required=False,
    )

    team = forms.ModelChoiceField(
        queryset=Team.objects.all(),
        required=False,
    )

    title = forms.CharField(max_length=150)

    message = forms.CharField(
        max_length=1000,
        widget=forms.Textarea(attrs={"rows": 5}),
    )

    delivery = forms.ChoiceField(
        choices=[
            ("in_app", "In-app notification"),
            ("email", "Email"),
            ("both", "Email and in-app"),
        ],
    )

    def clean(self):
        cleaned = super().clean()

        if (
            cleaned.get("audience") == "user"
            and not cleaned.get("recipient")
        ):
            self.add_error("recipient", "Select a user.")

        if (
            cleaned.get("audience") == "team"
            and not cleaned.get("team")
        ):
            self.add_error("team", "Select a team.")

        return cleaned


class PlatformSettingsForm(
    ManagementFormMixin,
    forms.ModelForm,
):

    class Meta:
        model = PlatformSettings
        exclude = ["updated_at"]

    def clean_support_email(self):
        email = self.cleaned_data["support_email"]

        if not email:
            raise forms.ValidationError(
                "A support email is required."
            )

        return email


class ReportForm(ManagementFormMixin, forms.Form):
    categories = (
        ("abuse", "Abuse or harassment"),
        ("cheating", "Cheating or hacking"),
        ("sabotage", "Sabotage or griefing"),
        ("fraud", "Impersonation or scams"),
        ("other", "Other violation"),
    )
    category = forms.ChoiceField(choices=[("", "Select a category"), *categories])
    subject = forms.CharField(label="Who or what are you reporting?", max_length=70)
    details = forms.CharField(
        label="What happened?", min_length=10, max_length=1200,
        widget=forms.Textarea(attrs={"rows": 5, "placeholder": "Describe the incident, when it happened and any match reference."}),
    )

    def __init__(self, *args, targeted=False, **kwargs):
        super().__init__(*args, **kwargs)
        if targeted:
            self.fields.pop("subject")
