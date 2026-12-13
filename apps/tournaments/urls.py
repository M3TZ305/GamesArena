from django.urls import path

from . import views

app_name = "tournaments"
urlpatterns = [
    path("", views.catalog, name="list"),
    path("create/", views.edit, name="create"),
    path("<slug:slug>/edit/", views.edit, name="edit"),
    path("<slug:slug>/delete/", views.delete, name="delete"),
    path("<slug:slug>/action/", views.action, name="action"),
    path("<slug:slug>/", views.detail, name="detail"),
]
