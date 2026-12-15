from django.urls import path

from . import (
    auth_views,
    profile_views,
    registration_views,
    views,
)
from .rate_limits import rate_limit

app_name = "accounts"

urlpatterns = [
    path(
        "register/",
        rate_limit("register", 10, 3600)(
            registration_views.register
        ),
        name="register",
    ),

    path(
        "verify-email/",
        rate_limit("verify_otp", 60, 900)(
            registration_views.verify_email
        ),
        name="verify_email",
    ),

    path(
        "resend-otp/",
        rate_limit("resend_otp", 20, 3600)(
            registration_views.resend_otp
        ),
        name="resend_otp",
    ),

    path(
        "resume-registration/",
        rate_limit(
            "resume_registration",
            20,
            900,
            field="username",
            field_limit=10,
        )(auth_views.resume_registration),
        name="resume_registration",
    ),

    path(
        "login/",
        rate_limit(
            "login",
            20,
            900,
            field="username",
            field_limit=10,
        )(auth_views.login_view),
        name="login",
    ),

    path(
        "logout/",
        auth_views.logout_view,
        name="logout",
    ),

    path(
        "password-reset/",
        rate_limit(
            "password_reset",
            20,
            3600,
            field="email",
            field_limit=5,
        )(auth_views.PasswordResetView.as_view()),
        name="password_reset",
    ),

    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(),
        name="password_reset_done",
    ),

    path(
        "reset/<uidb64>/<token>/",
        rate_limit(
            "password_reset_confirm",
            30,
            900,
        )(auth_views.PasswordResetConfirmView.as_view()),
        name="password_reset_confirm",
    ),

    path(
        "reset/done/",
        auth_views.PasswordResetCompleteView.as_view(),
        name="password_reset_complete",
    ),

    path(
        "password-change/",
        rate_limit(
            "password_change",
            20,
            900,
        )(auth_views.PasswordChangeView.as_view()),
        name="password_change",
    ),

    path(
        "password-change/done/",
        auth_views.PasswordChangeDoneView.as_view(),
        name="password_change_done",
    ),

    path(
        "check-username/",
        rate_limit(
            "check_username",
            120,
            60,
            methods=("GET",),
        )(registration_views.check_username),
        name="check_username",
    ),

    path(
        "profile/",
        profile_views.my_profile,
        name="profile",
    ),

    path(
        "profile/edit/",
        rate_limit(
            "profile_edit",
            30,
            900,
        )(profile_views.edit_profile),
        name="edit_profile",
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