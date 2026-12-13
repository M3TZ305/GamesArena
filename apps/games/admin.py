from django.contrib import admin

from .forms import GameForm
from .models import Game


@admin.register(Game)
class GameAdmin(admin.ModelAdmin):
    form = GameForm
    list_display = ("name", "platform", "category", "team_size", "is_active")
    list_filter = ("platform", "category", "is_active")
    search_fields = ("name",)
