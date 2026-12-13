from django import forms

from .models import Team


class TeamForm(forms.ModelForm):
    class Meta:
        model = Team
        fields = ["name", "tag", "game", "logo", "description", "is_recruiting"]
        widgets = {"description": forms.Textarea(attrs={"rows": 3})}
        help_texts = {"tag": "2–5 letters or digits", "logo": "PNG, JPEG or WebP · Up to 2 MB"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        if self.instance.pk:
            self.fields["game"].disabled = True
        else:
            self.fields["game"].queryset = self.fields["game"].queryset.filter(is_active=True)

    def clean_tag(self):
        tag = self.cleaned_data["tag"].upper()
        if not tag.isalnum() or not 2 <= len(tag) <= 5:
            raise forms.ValidationError("Use 2–5 letters or digits.")
        return tag
