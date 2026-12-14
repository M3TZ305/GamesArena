from django.contrib import admin

from .models import PlayerCard, Team, TeamRequest, TournamentRoster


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


@admin.register(PlayerCard)
class PlayerCardAdmin(admin.ModelAdmin):
    list_display = ("user", "public", "demo_index")
    list_filter = ("public",)
    search_fields = ("user__username",)
    readonly_fields = ("user", "demo_index")

    def has_add_permission(self, request):
        return False


@admin.register(TournamentRoster)
class LineupAdmin(admin.ModelAdmin):
    list_display = ("player", "squad", "competition", "role", "captain", "approved_at")
    list_select_related = ("entry__team", "entry__tournament", "player")
    search_fields = ("player__username", "entry__team__name", "entry__tournament__title")

    def squad(self, obj):
        return obj.entry.team

    def competition(self, obj):
        return obj.entry.tournament

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
