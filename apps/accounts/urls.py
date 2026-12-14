from django.urls import path

from apps.arena_access import access, sign_out

from . import registration_views, views

app_name = "accounts"

urlpatterns = [
    path(
        "register/",
        registration_views.register,
        name="register",
    ),
    path(
        "verify-email/",
        registration_views.verify_email,
        name="verify_email",
    ),
    path(
        "resend-otp/",
        registration_views.resend_otp,
        name="resend_otp",
    ),
    path("login/", access, name="login"),
    path("logout/", sign_out, name="logout"),
    path(
        "check-username/",
        registration_views.check_username,
        name="check_username",
    ),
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