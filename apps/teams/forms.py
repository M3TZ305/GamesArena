from django import forms

from apps.games.forms import ModeFormMixin
from .models import Team, TeamAvailability


class TeamForm(ModeFormMixin, forms.ModelForm):
    reserve_slots = forms.TypedChoiceField(choices=Team._meta.get_field("reserve_slots").choices, coerce=int, required=False, empty_value=0, initial=0)
    days = forms.MultipleChoiceField(choices=TeamAvailability.DAYS, required=False, label="Practice days",
                                     widget=forms.CheckboxSelectMultiple)
    window = forms.ChoiceField(choices=[("", "Flexible")] + TeamAvailability.WINDOWS, required=False,
                               label="Practice time (Riyadh)")

    class Meta:
        model = Team
        fields = ["name", "tag", "game", "game_mode", "wanted_roles", "reserve_slots", "logo", "description", "goal",
                  "platform", "skill", "region", "language", "days", "window", "is_recruiting"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}
        help_texts = {"tag": "2–5 letters or digits", "logo": "PNG, JPEG or WebP · Up to 2 MB"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            times = list(self.instance.schedule.all())
            if times:
                self.initial.update(days=[s.day for s in times], window=times[0].window)
            self.fields["game"].disabled = True
            self.fields["game_mode"].disabled = True
        else:
            self.fields["game"].queryset = self.fields["game"].queryset.filter(is_active=True)

    def sections(self):
        return [
            ("Team identity", [self[k] for k in ("name", "tag", "logo", "description")]),
            ("Game & roster", [self[k] for k in ("game", "game_mode", "wanted_roles", "reserve_slots", "is_recruiting")]),
            ("Match preferences", [self[k] for k in ("goal", "platform", "skill", "region", "language", "window", "days")]),
        ]

    def clean_wanted_roles(self):
        roles = self.cleaned_data["wanted_roles"]
        if roles.exclude(game=self.cleaned_data.get("game")).exists():
            raise forms.ValidationError("Choose roles from this game only.")
        return roles

    def clean_name(self):
        name = self.cleaned_data["name"]
        if Team.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This team name is already taken.")
        return name

    def clean_tag(self):
        tag = self.cleaned_data["tag"].upper()
        if not tag.isalnum() or not 2 <= len(tag) <= 5:
            raise forms.ValidationError("Use 2–5 letters or digits.")
        if Team.objects.filter(tag__iexact=tag).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This team tag is already taken.")
        return tag

    def clean(self):
        data = super().clean()
        game = data.get("game")
        slots = data.get("reserve_slots", 0)
        mode = data.get("game_mode")
        size = mode.team_size if mode else getattr(game, "team_size", 0)
        if size == 1 and slots:
            self.add_error("reserve_slots", "Solo entries have no substitutes.")
        elif self.instance.pk and self.instance.members.count() > size + slots:
            self.add_error("reserve_slots", "The roster already exceeds this limit.")
        if game and data.get("platform") and data["platform"] not in game.devices:
            self.add_error("platform", "Choose a supported device: " + ", ".join(game.devices))
        if bool(data.get("days")) != bool(data.get("window")):
            self.add_error("window" if data.get("days") else "days", "Choose both practice days and a time.")
        return data

    def save_schedule(self):
        self.instance.schedule.all().delete()
        TeamAvailability.objects.bulk_create([
            TeamAvailability(team=self.instance, day=day, window=self.cleaned_data["window"])
            for day in dict.fromkeys(self.cleaned_data["days"])
        ])
