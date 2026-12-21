from django.urls import path
from .views import announcements, records, support, workspaces

from .views import (
    administrator,
    game_config,
    games,
    management,
    organizer,
    player,
    routing,
)

app_name = "dashboard"

urlpatterns = [
    path("announcements/", announcements.center, name="announcements"),
    path("announcements/compose/", announcements.compose, name="compose"),
    path("announcements/<int:pk>/cancel/", announcements.cancel, name="cancel_announcement"),
    path("support/", support.tickets, name="tickets"),
    path("support/<int:pk>/", support.ticket, name="ticket"),
    path("support/<int:pk>/attachment/", support.attachment, name="ticket_attachment"),
    path("moderation/", workspaces.moderator, name="moderator"),
    path("captain/", workspaces.captain, name="captain"),
    path("reports/", records.report, name="report"),
    path("reports/<str:kind>/<int:target_id>/", records.report, name="report"),
    path("administrator/record/<str:section>/<int:pk>/", records.record, name="record"),
    path("administrator/analytics/", administrator.analytics, name="analytics"),

    path(
        "",
        routing.index,
        name="index",
    ),

    path(
        "administrator/",
        administrator.overview,
        name="administrator",
    ),

    # Games
    path(
        "administrator/games/",
        games.game_list,
        name="game_list",
    ),

    path(
        "administrator/games/add/",
        games.game_edit,
        name="game_add",
    ),

    path(
        "administrator/games/<int:pk>/edit/",
        games.game_edit,
        name="game_edit",
    ),

    path(
        "administrator/games/<int:pk>/status/",
        games.game_status,
        name="game_status",
    ),

    # Game modes and roles
    path(
        "administrator/game-config/<str:kind>/",
        game_config.config_list,
        name="game_config_list",
    ),

    path(
        "administrator/game-config/<str:kind>/add/",
        game_config.config_edit,
        name="game_config_add",
    ),

    path(
        "administrator/game-config/<str:kind>/<int:pk>/edit/",
        game_config.config_edit,
        name="game_config_edit",
    ),

    path(
        "administrator/game-config/<str:kind>/<int:pk>/status/",
        game_config.config_status,
        name="game_config_status",
    ),

    path(
        "administrator/manage/<str:section>/",
        management.management_list,
        name="management_list",
    ),

    path(
        "administrator/manage/<str:section>/<int:pk>/<str:action>/",
        management.management_action,
        name="management_action",
    ),

    # Other dashboards
    path(
        "organizer/",
        organizer.overview,
        name="organizer",
    ),

    path(
        "player/",
        player.overview,
        name="player",
    ),

]
