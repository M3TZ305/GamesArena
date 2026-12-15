from django.contrib import admin

from .forms import NotificationAdminForm
from .models import Notification, NotificationPreference


@admin.register(Notification)
class NotificationAdmin(admin.ModelAdmin):
    form = NotificationAdminForm

    list_display = (
        "title",
        "recipient",
        "category",
        "is_read",
        "created_at",
    )

    list_filter = (
        "category",
        ("read_at", admin.EmptyFieldListFilter),
        "created_at",
    )

    search_fields = (
        "title",
        "message",
        "recipient__username",
        "recipient__email",
    )

    list_select_related = ("recipient",)

    readonly_fields = ("created_at",)

    autocomplete_fields = ("recipient",)

    ordering = ("-created_at",)


@admin.register(NotificationPreference)
class NotificationPreferenceAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "in_app_enabled",
        "email_enabled",
    )

    list_filter = (
        "in_app_enabled",
        "email_enabled",
    )

    search_fields = (
        "user__username",
        "user__email",
    )

    list_select_related = ("user",)

    autocomplete_fields = ("user",)