import logging

from django.contrib import messages
from django.contrib.auth import login
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.debug import sensitive_post_parameters
from django.views.decorators.http import (
    require_GET,
    require_http_methods,
    require_POST,
)

from apps.notifications.services.email import send_verification_otp
from .forms import OTPVerificationForm, RegisterForm
from .models import EmailVerification, User
from .otp_services import (
    issue_otp,
    pending_verification,
    resend_wait,
    verify_otp,
)

logger = logging.getLogger(__name__)

PENDING_USER_KEY = "registration_user_id"


def get_pending_user(request):
    user_id = request.session.get(PENDING_USER_KEY)

    if not user_id:
        return None

    user = User.objects.filter(
        pk=user_id,
        is_active=False,
    ).first()

    if user and pending_verification(user):
        return user

    request.session.pop(PENDING_USER_KEY, None)

    return None


def deliver_otp(request, user, code):
    try:
        if send_verification_otp(user, code) != 1:
            raise RuntimeError("Email not submitted.")

    except (OSError, RuntimeError):
        logger.warning(
            "Verification email delivery failed for user %s",
            user.pk,
        )

        messages.error(
            request,
            "Unable to send the code. "
            "Please request a new one when available.",
        )

    else:
        messages.success(
            request,
            "A verification code has been sent to your email.",
        )


@sensitive_post_parameters("password1", "password2")
@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def register(request):
    if request.user.is_authenticated:
        return redirect("main:home")

    if get_pending_user(request):
        return redirect("accounts:verify_email")

    form = RegisterForm(
        request.POST if request.method == "POST" else None, request.FILES or None,
    )

    if request.method == "POST" and form.is_valid():
        try:
            with transaction.atomic():
                user = form.save()

                EmailVerification.objects.create(
                    user=user,
                    email=user.email,
                )

                user, code = issue_otp(user.pk)

        except IntegrityError:
            form.add_error(
                None,
                "This username or email is already registered.",
            )

        else:
            request.session.cycle_key()
            request.session[PENDING_USER_KEY] = user.pk

            deliver_otp(request, user, code)

            return redirect("accounts:verify_email")

    return render(
        request,
        "accounts/auth/register.html",
        {"form": form},
    )


@sensitive_post_parameters("code")
@never_cache
@csrf_protect
@require_http_methods(["GET", "POST"])
def verify_email(request):
    if request.user.is_authenticated:
        return redirect("main:home")

    user = get_pending_user(request)

    if user is None:
        messages.info(request, "Enter your email to resume verification. Your previous session is no longer active.")
        return redirect("accounts:resume_registration")

    form = OTPVerificationForm(
        request.POST if request.method == "POST" else None
    )

    if request.method == "POST" and form.is_valid():
        try:
            verified_user, error = verify_otp(
                user.pk,
                form.cleaned_data["code"],
            )

        except (
            User.DoesNotExist,
            EmailVerification.DoesNotExist,
        ):
            request.session.pop(PENDING_USER_KEY, None)

            return redirect("accounts:resume_registration")

        if error:
            form.add_error("code", error)

        else:
            request.session.pop(PENDING_USER_KEY, None)

            from apps.dashboard.services.platform import get_support_email
            from apps.moderation.services import active_user_ban

            ban = active_user_ban(verified_user)

            if ban:
                return render(
                    request,
                    "moderation/banned.html",
                    {
                        "ban": ban,
                        "support_email": get_support_email(),
                    },
                    status=403,
                )

            login(request, verified_user)

            request.session.set_expiry(0)

            messages.success(
                request,
                "Email verified. Welcome to GameArena!",
            )

            return redirect("main:home")

    verification = pending_verification(user)

    if verification is None:
        request.session.pop(PENDING_USER_KEY, None)

        return redirect("accounts:login")

    expires_at = verification.expires_at
    now = timezone.now()

    return render(
        request,
        "accounts/auth/verify_email.html",
        {
            "form": form,
            "email": user.email,
            "expires_at": expires_at,
            "expired": not expires_at or expires_at <= now,
            "resend_wait": resend_wait(verification, now),
        },
    )


@never_cache
@csrf_protect
@require_POST
def resend_otp(request):
    if request.user.is_authenticated:
        return redirect("main:home")

    user = get_pending_user(request)

    if user is None:
        messages.info(request, "Enter your email to resume verification. Your previous session is no longer active.")
        return redirect("accounts:resume_registration")

    try:
        user, code = issue_otp(user.pk)

    except ValidationError as error:
        messages.error(
            request,
            " ".join(error.messages),
        )

    except (
        User.DoesNotExist,
        EmailVerification.DoesNotExist,
    ):
        request.session.pop(PENDING_USER_KEY, None)

        return redirect("accounts:resume_registration")

    else:
        deliver_otp(request, user, code)

    return redirect("accounts:verify_email")


@never_cache
@require_GET
def check_username(request):
    username = request.GET.get("username", "")

    try:
        username = RegisterForm.base_fields["username"].clean(
            username
        )

    except ValidationError as error:
        return JsonResponse({
            "available": False,
            "message": error.messages[0],
        })

    available = not User.objects.filter(
        username__iexact=username
    ).exists()

    return JsonResponse({
        "available": available,
        "message": (
            "Username is available."
            if available
            else "This username is already taken."
        ),
    })