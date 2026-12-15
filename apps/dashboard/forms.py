from django import forms

from apps.games.forms import GameForm
from apps.games.models import Game, GameMode, GameRole


class ManagementFormMixin:

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        for field in self.fields.values():

            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"

            elif isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "form-select"

            else:
                field.widget.attrs["class"] = "form-control"


class DashboardGameForm(ManagementFormMixin, GameForm):

    class Meta(GameForm.Meta):
        fields = [
            "name",
            "category",
            "platform",
            "team_size",
            "cover",
            "description",
        ]


class DashboardGameModeForm(
    ManagementFormMixin,
    forms.ModelForm,
):

    class Meta:
        model = GameMode
        fields = ["game", "name", "team_size"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance.pk:
            self.fields["game"].disabled = True

            if (
                self.instance.team_size
                == self.instance.game.team_size
            ):
                self.fields["team_size"].disabled = True

        else:
            self.fields["game"].queryset = (
                Game.objects.filter(is_active=True)
            )


class DashboardGameRoleForm(
    ManagementFormMixin,
    forms.ModelForm,
):

    class Meta:
        model = GameRole
        fields = ["game", "name"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)

        if self.instance.pk:
            self.fields["game"].disabled = True

        else:
            self.fields["game"].queryset = (
                Game.objects.filter(is_active=True)
            )