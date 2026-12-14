from django.contrib import admin

from .models import Tournament, TournamentRegistration


@admin.register(Tournament)
class TournamentAdmin(admin.ModelAdmin):
    exclude = ("recruiting",)
    list_display = ("featured", "title", "game", "organizer", "status", "start_date")
    list_editable = ("featured",)
    list_display_links = ("title",)
    search_fields = ("title", "organizer__username")
    list_filter = ("status", "game")
    readonly_fields = ("status", "winner", "game", "game_mode", "organizer", "max_teams")

    def has_add_permission(self, request):
        return False


@admin.register(TournamentRegistration)
class RegistrationAdmin(admin.ModelAdmin):
    list_display = ("team", "tournament", "status", "registered_at")
    list_filter = ("status", "tournament")
    search_fields = ("team__name", "tournament__title")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False
