from django.contrib import admin

from apps.dashboard.permissions import get_dashboard_role
from .forms import GameForm
from .models import Game, GameMode, GameRole, PlayerGameProfile


@admin.register(Game)
class GameAdmin(admin.ModelAdmin):
    form = GameForm
    exclude = ("saved_by",)
    list_display = ("name", "platform", "category", "team_size", "is_active")
    list_filter = ("platform", "category", "is_active")
    search_fields = ("name",)

@admin.register(GameMode)
class ModeAdmin(admin.ModelAdmin):
    list_display = ("game", "name", "team_size", "is_active")
    list_filter = ("game", "is_active")


@admin.register(GameRole)
class RoleAdmin(admin.ModelAdmin):
    list_display = ("game", "name")
    list_filter = ("game",)
    def get_readonly_fields(self, request, obj=None):
        return ("game",) if obj else ()


@admin.register(PlayerGameProfile)
class PlayerAdmin(admin.ModelAdmin):
    list_display = ("alias", "game", "user", "looking")
    list_filter = ("game", "looking")
    search_fields = ("alias", "user__username")
    readonly_fields = ("user", "game", "preferred_mode", "roles")

    def has_change_permission(self, request, obj=None):
        return get_dashboard_role(request.user) == "administrator" and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return get_dashboard_role(request.user) == "administrator" and super().has_delete_permission(request, obj)

    def has_add_permission(self, request):
        return False
