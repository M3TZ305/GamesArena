from django.urls import path

from . import views

app_name = "games"
urlpatterns = [
    path("compare/side-by-side/", views.compare, name="compare"),
    path("", views.catalog, name="list"),
    path("create/", views.edit, name="create"),
    path("<slug:slug>/profile/", views.profile, name="profile"),
    path("<slug:slug>/invite/", views.invite, name="invite"),
    path("<slug:slug>/save/", views.save_game, name="save"),
    path("<slug:slug>/edit/", views.edit, name="edit"),
    path("<slug:slug>/delete/", views.delete, name="delete"),
    path("<slug:slug>/", views.detail, name="detail"),
]
