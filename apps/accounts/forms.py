from django import forms

from .models import OrganizerApplication


class OrganizerApplicationForm(forms.ModelForm):
    class Meta:
        model = OrganizerApplication

        fields = [
            "reason",
            "experience",
        ]

        widgets = {
            "reason": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 5,
                    "placeholder": "Describe your motivation...",
                    "maxlength": 1000,
                }
            ),
            "experience": forms.Textarea(
                attrs={
                    "class": "form-control",
                    "rows": 5,
                    "placeholder": "Describe your previous experience...",
                    "maxlength": 1000,
                }
            ),
        }

    def clean_reason(self):
        reason = self.cleaned_data["reason"].strip()

        if not reason:
            raise forms.ValidationError(
                "Please provide a reason for applying."
            )

        return reason