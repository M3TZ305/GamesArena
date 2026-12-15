from django.contrib import admin

from .models import AuditLog


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = (
        "actor_username",
        "action",
        "target_type",
        "target_id",
        "created_at",
    )

    list_filter = (
        "action",
        "target_type",
        "created_at",
    )

    search_fields = (
        "actor_username",
        "action",
        "description",
        "target_id",
    )

    readonly_fields = (
        "actor",
        "actor_username",
        "action",
        "target_type",
        "target_id",
        "description",
        "created_at",
    )

    list_select_related = ("actor",)

    actions = None

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False