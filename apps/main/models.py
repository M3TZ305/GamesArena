from uuid import uuid4

from django.conf import settings
from django.core.files.storage import FileSystemStorage, storages
from django.db import models


def support_storage():
    if settings.USE_R2_STORAGE:
        return storages["r2_private"]
    return FileSystemStorage(location=settings.BASE_DIR / "private_uploads")


def support_path(instance, filename):
    return f"support/{uuid4().hex}.{filename.rsplit('.', 1)[-1].lower()}"


class Ticket(models.Model):
    class Category(models.TextChoices):
        GENERAL = "general", "General support"
        APPEAL = "appeal", "Ban appeal"
        PRIVACY = "privacy", "Account & privacy"

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        REVIEW = "review", "In review"
        RESOLVED = "resolved", "Resolved"
        CLOSED = "closed", "Closed"

    owner = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.CASCADE)
    guest_email = models.EmailField(blank=True)
    category = models.CharField(max_length=12, choices=Category)
    subject = models.CharField(max_length=100)
    message = models.TextField(max_length=3000)
    attachment = models.FileField(storage=support_storage, upload_to=support_path, blank=True)
    status = models.CharField(max_length=12, choices=Status, default=Status.PENDING)
    created = models.DateTimeField(auto_now_add=True)
    updated = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated", "-pk"]

    @property
    def reference(self):
        return f"GA-{self.pk:06d}"


class TicketUpdate(models.Model):
    ticket = models.ForeignKey(Ticket, related_name="updates", on_delete=models.CASCADE)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    status = models.CharField(max_length=12, choices=Ticket.Status)
    message = models.TextField(max_length=3000, blank=True)
    created = models.DateTimeField(auto_now_add=True)
    email_sent = models.BooleanField(default=False)

    class Meta:
        ordering = ["pk"]
