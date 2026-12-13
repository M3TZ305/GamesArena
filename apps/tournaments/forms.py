from django import forms
from django.utils import timezone

from .models import Tournament


class TournamentForm(forms.ModelForm):
    class Meta:
        model = Tournament
        fields = ["title", "game", "max_teams", "prize_pool", "registration_start",
                  "registration_end", "start_date", "banner", "description", "rules"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "rules": forms.Textarea(attrs={"rows": 4}),
            **{key: forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"})
               for key in ("registration_start", "registration_end", "start_date")},
        }
        labels = {"prize_pool": "Prize pool (SAR)", "max_teams": "Bracket size",
                  "start_date": "Tournament start", "registration_start": "Registration opens",
                  "registration_end": "Registration closes"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["game"].queryset = self.fields["game"].queryset.filter(is_active=True)
        if self.instance.pk and self.instance.registrations.exists():
            for name in ("game", "max_teams", "registration_start"):
                self.fields[name].disabled = True

    def clean_registration_end(self):
        end = self.cleaned_data["registration_end"]
        if end <= timezone.now():
            raise forms.ValidationError("Choose a future closing time.")
        return end
