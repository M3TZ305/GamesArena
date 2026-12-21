from django import forms
from django.db.models import Q
from django.utils import timezone

from apps.games.forms import ModeFormMixin
from .models import Tournament
from .rules import match_rules


class TournamentForm(ModeFormMixin, forms.ModelForm):
    first = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2, required=False, label="1st place (SAR)")
    second = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2, required=False, label="2nd place (SAR)")
    third = forms.DecimalField(min_value=0, max_digits=10, decimal_places=2, required=False, label="3rd place (SAR)")

    class Meta:
        model = Tournament
        fields = ["title", "game", "game_mode", "max_teams", "entry_fee", "prize_pool", "registration_start",
                  "registration_end", "start_date", "banner", "description", "rules", "platform", "region", "mode", "venue", "end_date", "check_in_start", "check_in_end"]
        widgets = {
            "description": forms.Textarea(attrs={"rows": 3}),
            "rules": forms.Textarea(attrs={"rows": 4}),
            **{key: forms.DateTimeInput(format="%Y-%m-%dT%H:%M", attrs={"type": "datetime-local"})
               for key in ("registration_start", "registration_end", "start_date", "end_date", "check_in_start", "check_in_end")},
        }
        help_texts = {"entry_fee": "Per team, for display only. No payment is collected."}
        labels = {"entry_fee": "Team entry fee (SAR)", "prize_pool": "Prize pool (SAR)", "max_teams": "Bracket size",
                  "start_date": "Tournament start", "registration_start": "Registration opens",
                  "registration_end": "Registration closes"}

    def clean_entry_fee(self):
        return self.cleaned_data.get("entry_fee") or 0

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rules"].label = "Additional tournament rules"
        self.fields["rules"].required = False
        if self.instance.pk:
            self.initial["rules"] = self.instance.organizer_rules
        for key in ("mode", "region", "entry_fee"):
            self.fields[key].required = False
        if self.instance.pk:
            for prize in self.instance.prizes.all():
                self.initial[("first", "second", "third")[prize.place - 1]] = prize.amount
        # Keep existing selections valid when the catalog retires a game or mode.
        game = self.fields["game"]
        game.queryset = game.queryset.filter(Q(is_active=True) | Q(pk=self.instance.game_id))
        if self.instance.pk:
            original = self.instance.registration_end
            self.fields["registration_end"].widget.attrs["data-original"] = (
                timezone.localtime(original).strftime("%Y-%m-%dT%H:%M")
            )
            mode = self.fields["game_mode"]
            mode.queryset = mode.queryset.model.objects.filter(
                Q(is_active=True) | Q(pk=self.instance.game_mode_id)
            ).select_related("game")
        if self.instance.pk and self.instance.registrations.exists():
            for name in (
                "entry_fee", "game", "game_mode", "max_teams", "registration_start",
                "registration_end", "start_date", "end_date", "check_in_start",
                "check_in_end", "platform", "mode", "region",
            ):
                self.fields[name].disabled = True

    def rule_options(self):
        return {
            str(mode.pk): match_rules(mode.game.slug, mode.team_size)
            for mode in self.fields["game_mode"].queryset
        }

    def clean_rules(self):
        notes = self.cleaned_data["rules"]
        game = self.cleaned_data.get("game")
        mode = self.cleaned_data.get("game_mode")
        if not game:
            return notes
        standard = match_rules(game.slug, mode.team_size if mode else game.team_size)
        if notes.casefold() in {"test", "gg", "rules", "n/a"}:
            notes = ""
        if not standard and not notes:
            raise forms.ValidationError("Specify the match format, winning condition and tie-break for this mode.")
        return notes or "\n".join(standard)

    def clean_registration_end(self):
        end = self.cleaned_data["registration_end"]
        original = self.instance.registration_end
        if self.instance.pk and (end == original or end == original.replace(second=0, microsecond=0)):
            return original
        if end <= timezone.now():
            raise forms.ValidationError("Choose a future closing time.")
        return end

    def clean(self):
        data = super().clean()
        data["mode"] = data.get("mode") or "online"
        data["region"] = data.get("region") or "sa"
        game = data.get("game")
        if game and not data.get("platform"):
            data["platform"] = game.platform
        amounts = [data.get(key) for key in ("first", "second", "third")]
        if all(value is None for value in amounts):
            amounts[0] = data.get("prize_pool")
        self.amounts = [value or 0 for value in amounts]
        if sum(self.amounts) != data.get("prize_pool"):
            self.add_error("first", "Place amounts must add up to the prize pool.")
        if self.amounts != sorted(self.amounts, reverse=True):
            self.add_error("first", "Higher places must receive at least as much as lower places.")
        return data

    def save_prizes(self, event):
        event.prizes.all().delete()
        for place, amount in enumerate(self.amounts, start=1):
            if amount:
                event.prizes.create(place=place, amount=amount)
