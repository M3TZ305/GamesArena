from django import forms

from .catalog import MODES
from .models import Game, GameMode, PlayerGameProfile


class GameForm(forms.ModelForm):
    class Meta:
        model = Game
        fields = ["name", "category", "platform", "team_size", "cover", "description", "is_active"]
        widgets = {"description": forms.Textarea(attrs={"rows": 4})}

    def clean_name(self):
        name = self.cleaned_data["name"]
        if Game.objects.filter(name__iexact=name).exclude(pk=self.instance.pk).exists():
            raise forms.ValidationError("This game name is already taken.")
        return name

    def clean_team_size(self):
        size = self.cleaned_data["team_size"]
        if self.instance.pk and size != self.instance.team_size and (
            self.instance.teams.exists() or self.instance.tournaments.exists()
        ):
            raise forms.ValidationError("Roster size is locked once teams or events exist.")
        return size


class GameOptions(forms.Select):
    def create_option(self, name, value, label, selected, index, **kwargs):
        option = super().create_option(name, value, label, selected, index, **kwargs)
        if hasattr(value, "instance"):
            obj = value.instance
            option["attrs"]["data-game"] = obj.game_id
            if isinstance(obj, GameMode):
                option["attrs"]["data-default"] = int(obj.team_size == obj.game.team_size)
        return option


class RoleOptions(forms.SelectMultiple, GameOptions):
    pass


class ModeFormMixin:
    class Media:
        js = ["games/js/modes.js"]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        field = self.fields["game_mode"]
        field.queryset = GameMode.objects.filter(is_active=True).select_related("game")
        field.empty_label = "Game default"
        field.widget = GameOptions(choices=field.choices)
        if "wanted_roles" in self.fields:
            roles = self.fields["wanted_roles"]
            roles.queryset = roles.queryset.filter(
                is_active=True
            )
            roles.widget = RoleOptions(choices=roles.choices)
            roles.help_text = "Optional. Select the roles your team needs."

    def clean_game_mode(self):
        game = self.cleaned_data.get("game")
        mode = self.cleaned_data.get("game_mode")
        if not game:
            return None
        if mode and mode.game_id != game.pk:
            raise forms.ValidationError("Choose a mode from the selected game.")
        if not mode:
            mode = game.modes.filter(is_active=True, team_size=game.team_size).first()
        if game.slug == "fortnite" and (not mode or MODES["fortnite"].get(mode.team_size) != mode.name):
            raise forms.ValidationError("Choose Duo or Squad.")
        return mode


class PlayerForm(forms.ModelForm):
    class Meta:
        model = PlayerGameProfile
        fields = ["alias", "rank", "specialty", "preferred_mode", "platform", "skill", "roles", "region",
                  "availability", "goal", "language", "looking"]
        widgets = {"roles": forms.CheckboxSelectMultiple}
        labels = {"alias": "Gaming name", "looking": "List me in Find players"}
        help_texts = {
            "availability": "For matching, use days and periods in English, e.g. Friday evenings (Riyadh time).",
            "looking": "When enabled, signed-in players can see these details. Captains can invite you.",
        }

    def __init__(self, *args, game, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["rank"].label = "In-game rank (self-reported)"
        self.fields["specialty"].label = {
            "valorant": "Preferred maps / agents",
            "tekken-8": "Main fighter",
            "overwatch": "Main heroes",
            "ea-sports-fc": "Formation / play style",
            "fortnite": "Preferred drop / rotation",
            "counter-strike-2": "Preferred maps",
            "rocket-league": "Rotation / play style",
            "league-of-legends": "Main champions",
        }.get(game.slug, "Play style")
        for name in ("rank", "specialty"):
            self.fields[name].help_text = "Optional. Visible on your public player card."
        account = self.instance.user
        if account.competition_staff:
            self.fields["looking"].disabled = True
            self.initial["looking"] = False
            self.fields["looking"].help_text = "Recruitment is available to players only."
        if getattr(getattr(account, "profile", None), "gaming_name", "") and getattr(
                getattr(account, "player_card", None), "public", False):
            # Keep the private in-game alias as a fallback, never overwrite it on a display-name change.
            self.fields.pop("alias")
            if not self.instance.alias:
                self.instance.alias = account.username[:40]
        else:
            self.fields["alias"].label = "In-game alias"
            self.fields["alias"].help_text = "Shown in recruitment when your public gaming name is unavailable."
        self.fields["platform"].choices = [(d, d) for d in game.devices]
        self.fields["roles"].queryset = game.roles.filter(
            is_active=True
        )
        self.fields["preferred_mode"].queryset = game.modes.filter(is_active=True)
        self.fields["preferred_mode"].empty_label = "Any mode"
        if game.slug == "fortnite":
            self.fields["preferred_mode"].required = True
            self.fields["preferred_mode"].initial = game.modes.filter(is_active=True, team_size=game.team_size).first()
            self.fields["preferred_mode"].empty_label = None
