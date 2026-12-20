from django.urls import path

from . import views, schedule

app_name = "tournaments"
urlpatterns = [
    path("matches/<int:pk>/evidence/", views.evidence, name="evidence"),
    path("<slug:slug>/rating/", views.rate, name="rate"),
    path("schedule/calendar/", schedule.calendar, name="calendar"),
    path("", views.catalog, name="list"),
    path("organizer/dashboard/", views.dashboard, name="dashboard"),
    path("create/", views.edit, name="create"),
    path("<slug:slug>/participants.csv", views.export, name="export"),
    path("<slug:slug>/edit/", views.edit, name="edit"),
    path("<slug:slug>/delete/", views.delete, name="delete"),
    path("<slug:slug>/action/", views.action, name="action"),
    path("<slug:slug>/", views.detail, name="detail"),
]
