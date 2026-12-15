from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth import views as django_auth_views
from django.core.exceptions import ValidationError
from django.shortcuts import redirect, render
from django.urls import reverse_lazy
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import require_http_methods, require_POST

from .auth_forms import (
    GameArenaPasswordChangeForm,
    GameArenaPasswordResetForm,
    GameArenaSetPasswordForm,
    LoginForm,
    RegistrationRecoveryForm,
)
from .models import EmailVerification, User
from .otp_services import issue_otp, pending_verification, resend_wait
from .registration_views import PENDING_USER_KEY, deliver_otp


def get_safe_next_url(request):
    next_url = (
        request.POST.get("next")
        or request.GET.get("next")
        or ""
    )

    if (
        next_url.startswith("/")
        and not next_url.startswith("//")
        and url_has_allowed_host_and_scheme(
            url=next_url,
            allowed_hosts={request.get_host()},
            require_https=request.is_secure(),
        )
    ):
        return next_url

    return ""


@sensitive_post_parameters("password")
@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def login_view(request):
    next_url = get_safe_next_url(request)

    if request.user.is_authenticated:
        return redirect(
            next_url or settings.LOGIN_REDIRECT_URL
        )

    form = LoginForm(
        request=request,
        data=request.POST if request.method == "POST" else None,
    )

    if request.method == "POST" and form.is_valid():
        user = form.get_user()

        request.session.pop(PENDING_USER_KEY, None)

        login(request, user)

        if form.cleaned_data["remember_me"]:
            request.session.set_expiry(
                settings.REMEMBER_ME_SECONDS
            )
        else:
            request.session.set_expiry(0)

        messages.success(
            request,
            f"Welcome back, {user.first_name or user.username}!",
        )

        return redirect(
            next_url or settings.LOGIN_REDIRECT_URL
        )

    ban = getattr(request, "gamearena_ban", None)

    if ban:
        from apps.dashboard.services.platform import get_support_email

        return render(
            request,
            "moderation/banned.html",
            {
                "ban": ban,
                "support_email": get_support_email(),
            },
            status=403,
        )

    return render(
        request,
        "accounts/auth/login.html",
        {
            "form": form,
            "next": next_url,
        },
    )


@never_cache
@csrf_protect
@require_POST
def logout_view(request):
    logout(request)

    messages.success(
        request,
        "You have been logged out successfully.",
    )

    return redirect(settings.LOGOUT_REDIRECT_URL)


class PasswordResetView(django_auth_views.PasswordResetView):
    form_class = GameArenaPasswordResetForm

    template_name = "accounts/auth/auth_action.html"

    email_template_name = "notifications/emails/password_reset.txt"

    html_email_template_name = (
        "notifications/emails/password_reset.html"
    )

    subject_template_name = (
        "notifications/emails/password_subject.txt"
    )

    success_url = reverse_lazy(
        "accounts:password_reset_done"
    )

    extra_email_context = {  # noqa: RUF012
        "expiry_minutes": settings.PASSWORD_RESET_TIMEOUT // 60,
    }

    extra_context = {
        "page_title": "Forgot Password?",
        "eyebrow": "ACCOUNT RECOVERY",
        "description": (
            "Enter your account email to receive a secure reset link."
        ),
        "icon": "bi-key",
        "button_text": "Send Reset Link",
        "mode": "reset_request",
    }


class PasswordResetDoneView(
    django_auth_views.PasswordResetDoneView
):
    template_name = "accounts/auth/auth_status.html"

    extra_context = {
        "page_title": "Check Your Email",
        "eyebrow": "ACCOUNT RECOVERY",
        "description": (
            "If an active account matches that email address, "
            "you will receive a password reset link shortly. "
            "Please check your inbox and spam folder."
        ),
        "icon": "bi-envelope-check",
        "button_text": "Back to Login",
        "button_url_name": "accounts:login",
    }


class PasswordResetConfirmView(
    django_auth_views.PasswordResetConfirmView
):
    form_class = GameArenaSetPasswordForm

    template_name = "accounts/auth/auth_action.html"

    success_url = reverse_lazy(
        "accounts:password_reset_complete"
    )

    post_reset_login = False

    extra_context = {
        "page_title": "Reset Password",
        "eyebrow": "ACCOUNT RECOVERY",
        "description": "Create a new secure password.",
        "icon": "bi-shield-lock",
        "button_text": "Reset Password",
        "mode": "reset_confirm",
    }


class PasswordResetCompleteView(
    django_auth_views.PasswordResetCompleteView
):
    template_name = "accounts/auth/auth_status.html"

    extra_context = {
        "page_title": "Password Reset Successful",
        "eyebrow": "ACCOUNT SECURED",
        "description": (
            "Your password has been updated. "
            "You can now sign in with your new password."
        ),
        "icon": "bi-check-circle",
        "button_text": "Sign In",
        "button_url_name": "accounts:login",
    }


class PasswordChangeView(
    django_auth_views.PasswordChangeView
):
    form_class = GameArenaPasswordChangeForm

    template_name = "accounts/auth/auth_action.html"

    success_url = reverse_lazy(
        "accounts:password_change_done"
    )

    extra_context = {
        "page_title": "Change Password",
        "eyebrow": "ACCOUNT SECURITY",
        "description": (
            "Enter your current password and choose a new one."
        ),
        "icon": "bi-shield-lock",
        "button_text": "Change Password",
        "mode": "password_change",
    }


class PasswordChangeDoneView(
    django_auth_views.PasswordChangeDoneView
):
    template_name = "accounts/auth/auth_status.html"

    extra_context = {
        "page_title": "Password Changed",
        "eyebrow": "ACCOUNT SECURED",
        "description": (
            "Your password has been changed successfully. "
            "Your current session remains active."
        ),
        "icon": "bi-check-circle",
        "button_text": "Back to Home",
        "button_url_name": "main:home",
    }


@sensitive_post_parameters("password")
@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def resume_registration(request):
    if request.user.is_authenticated:
        return redirect("main:home")

    form = RegistrationRecoveryForm(
        request.POST if request.method == "POST" else None
    )

    if request.method == "POST" and form.is_valid():
        user = form.get_user()

        verification = pending_verification(user)

        if verification is None:
            form.add_error(
                None,
                "Registration is no longer pending.",
            )

        else:
            request.session.cycle_key()
            request.session[PENDING_USER_KEY] = user.pk

            if resend_wait(verification) == 0:
                try:
                    user, code = issue_otp(user.pk)

                except (
                    ValidationError,
                    User.DoesNotExist,
                    EmailVerification.DoesNotExist,
                ):
                    messages.info(
                        request,
                        "Please check your verification status.",
                    )

                else:
                    deliver_otp(request, user, code)

            else:
                messages.info(
                    request,
                    "Use your latest code or wait until you can resend.",
                )

            return redirect("accounts:verify_email")

    return render(
        request,
        "accounts/auth/auth_action.html",
        {
            "form": form,
            "page_title": "Resume Registration",
            "eyebrow": "ACCOUNT VERIFICATION",
            "description": (
                "Enter your registration credentials "
                "to continue email verification."
            ),
            "icon": "bi-envelope-check",
            "button_text": "Continue Verification",
            "mode": "resume_registration",
        },
    )