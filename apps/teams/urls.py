from django.urls import path

from . import community, views

app_name = "teams"
urlpatterns = [
    path("<slug:slug>/friendly/", views.friendly, name="friendly"),
    path("community/players/<str:username>/watch/", community.watch, name="watch"),
    path("community/compare/teams/", community.compare_teams, name="compare_teams"),
    path("", views.catalog, name="list"),
    path("community/players/", community.directory, name="community"),
    path("community/customize/", community.customize, name="customize"),
    path("community/visibility/", community.visibility, name="visibility"),
    path("community/compare/", community.compare, name="compare"),
    path("community/players/<str:username>/", community.player, name="player"),
    path("create/", views.edit, name="create"),
    path("<slug:slug>/edit/", views.edit, name="edit"),
    path("<slug:slug>/delete/", views.delete, name="delete"),
    path("<slug:slug>/action/", views.action, name="action"),
    path("<slug:slug>/", views.detail, name="detail"),
]
