from django import forms

from apps.arena import check_image
from .models import Ticket, TicketUpdate


class TicketForm(forms.ModelForm):
    attachment = forms.ImageField(
        required=False, validators=[check_image],
        widget=forms.FileInput(attrs={"accept": "image/png,image/jpeg,image/webp"}),
    )

    class Meta:
        model = Ticket
        fields = ["category", "guest_email", "subject", "message", "attachment"]
        widgets = {
            "subject": forms.TextInput(attrs={"placeholder": "Briefly describe the issue"}),
            "message": forms.Textarea(attrs={"rows": 5, "placeholder": "What happened? Include any relevant team, tournament or ban reference."}),
        }

    def __init__(self, *args, user, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["category"].choices = Ticket.Category.choices
        if user.is_authenticated:
            self.fields.pop("guest_email")
            self.instance.owner = user
        else:
            self.fields["guest_email"].required = True
            self.fields["guest_email"].label = "Reply email"

    def clean_attachment(self):
        upload = self.cleaned_data["attachment"]
        if upload and upload.image.format not in {"JPEG", "PNG", "WEBP"}:
            raise forms.ValidationError("Choose a PNG, JPEG or WebP image.")
        return upload


class UpdateForm(forms.ModelForm):
    class Meta:
        model = TicketUpdate
        fields = ["status", "message"]
        widgets = {
            "message": forms.Textarea(attrs={"rows": 4, "class": "form-control"}),
            "status": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, ticket, **kwargs):
        super().__init__(*args, **kwargs)
        self.instance.ticket = ticket
        self.fields["status"].initial = ticket.status
        self.fields["status"].choices = [
            (key, label) for key, label in Ticket.Status.choices
            if key != Ticket.Status.PENDING or key == ticket.status
        ]

    def clean(self):
        data = super().clean()
        status = data.get("status")
        if status and not data.get("message") and (
            status == self.instance.ticket.status or status in (Ticket.Status.RESOLVED, Ticket.Status.CLOSED)
        ):
            self.add_error("message", "Include a reply before saving this update.")
        return data
