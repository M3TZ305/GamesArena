from django import forms

from .models import Game


class GameForm(forms.ModelForm):
    class Meta:
        model = Game
        fields = ["name", "category", "platform", "team_size", "cover", "description", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def clean_team_size(self):
        size = self.cleaned_data["team_size"]
        if self.instance.pk and size != self.instance.team_size and (
            self.instance.teams.exists() or self.instance.tournaments.exists()
        ):
            raise forms.ValidationError("Roster size is locked once teams or events exist.")
        return size
