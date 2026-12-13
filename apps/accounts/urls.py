from django.urls import path

from apps.arena_access import urlpatterns as temporary_auth_urls

from . import views


app_name = "accounts"

urlpatterns = [
    path(
        "organizer/",
        views.organizer_overview,
        name="organizer_overview",
    ),
    path(
        "organizer/apply/",
        views.organizer_apply,
        name="organizer_apply",
    ),
    path(
        "organizer/applications/",
        views.organizer_applications,
        name="organizer_applications",
    ),
    path(
        "organizer/applications/<int:pk>/edit/",
        views.organizer_application_edit,
        name="organizer_application_edit",
    ),
    path(
        "organizer/applications/<int:pk>/cancel/",
        views.organizer_application_cancel,
        name="organizer_application_cancel",
    ),
]

urlpatterns += temporary_auth_urls