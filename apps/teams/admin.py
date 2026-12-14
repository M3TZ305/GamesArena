from django.contrib import admin

from .models import Team, TeamRequest


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "tag", "game", "captain", "is_recruiting")
    search_fields = ("name", "tag", "captain__username")
    list_filter = ("game", "game_mode", "is_recruiting", "region", "skill")
    readonly_fields = ("game", "game_mode", "wanted_roles", "captain", "saved_by")

    def has_add_permission(self, request):
        return False


@admin.register(TeamRequest)
class RequestAdmin(admin.ModelAdmin):
    list_display = ("user", "team", "kind", "status", "created_at")
    list_filter = ("status", "kind")
    search_fields = ("team__name", "user__username")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
