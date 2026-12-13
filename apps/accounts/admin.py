from django.contrib import admin
from django.contrib.auth.admin import UserAdmin

from .models import Profile, User

admin.site.register(User, UserAdmin)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):

    list_display = (
        "user",
        "gaming_name",
        "country",
    )

    search_fields = (
        "user__username",
        "user__email",
        "gaming_name",
    )

    list_filter = (
        "country",
    )