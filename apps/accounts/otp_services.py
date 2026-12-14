import secrets
from datetime import timedelta
from math import ceil

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.crypto import constant_time_compare, salted_hmac

from .models import EmailVerification, User


def code_digest(verification, code):
    return salted_hmac(
        "gamearena.registration.otp",
        f"{verification.user_id}:{verification.email}:{verification.nonce}:{code}",
        algorithm="sha256",
    ).hexdigest()


def resend_wait(verification, now=None):
    now = now or timezone.now()
    current = now.timestamp()

    history = sorted(
        stamp for stamp in verification.send_history
        if stamp > current - 3600
    )

    wait = 0

    if verification.last_sent_at:
        wait = max(
            0,
            ceil(
                (
                    verification.last_sent_at
                    + timedelta(seconds=settings.OTP_RESEND_SECONDS)
                    - now
                ).total_seconds()
            ),
        )

    if len(history) >= settings.OTP_MAX_SENDS_PER_HOUR:
        index = len(history) - settings.OTP_MAX_SENDS_PER_HOUR
        wait = max(
            wait,
            ceil(history[index] + 3600 - current),
        )

    return wait


def pending_verification(user):
    return EmailVerification.objects.filter(
        user=user,
        email=user.email,
        verified_at__isnull=True,
        user__is_active=False,
    ).first()


@transaction.atomic
def issue_otp(user_id):
    user = User.objects.select_for_update().get(pk=user_id)

    verification = EmailVerification.objects.select_for_update().get(
        user=user
    )

    if (
        user.is_active
        or verification.verified_at
        or verification.email != user.email
    ):
        raise ValidationError(
            "This registration is no longer pending."
        )

    now = timezone.now()
    wait = resend_wait(verification, now)

    if wait:
        raise ValidationError(
            f"Please wait {wait} seconds before requesting another code."
        )

    limit = 10 ** settings.OTP_LENGTH

    code = f"{secrets.randbelow(limit):0{settings.OTP_LENGTH}d}"

    # Ensure the replacement code differs from the previous code.
    if verification.code_hash and constant_time_compare(
        verification.code_hash,
        code_digest(verification, code),
    ):
        replacement = (
            int(code) + 1 + secrets.randbelow(limit - 1)
        ) % limit

        code = f"{replacement:0{settings.OTP_LENGTH}d}"

    verification.nonce = secrets.token_hex(32)
    verification.code_hash = code_digest(verification, code)

    verification.expires_at = now + timedelta(
        seconds=settings.OTP_EXPIRY_SECONDS
    )

    verification.last_sent_at = now
    verification.attempts = 0

    verification.send_history = [
        stamp for stamp in verification.send_history
        if stamp > now.timestamp() - 3600
    ] + [now.timestamp()]

    verification.save()

    return user, code


@transaction.atomic
def verify_otp(user_id, code):
    user = User.objects.select_for_update().get(pk=user_id)

    verification = EmailVerification.objects.select_for_update().get(
        user=user
    )

    now = timezone.now()

    if (
        user.is_active
        or verification.verified_at
        or verification.email != user.email
    ):
        return None, "This registration is no longer pending."

    if (
        not verification.code_hash
        or not verification.expires_at
        or now >= verification.expires_at
    ):
        return None, "This code has expired. Request a new code."

    if verification.attempts >= settings.OTP_MAX_ATTEMPTS:
        return None, "Too many incorrect attempts. Request a new code."

    if not constant_time_compare(
        verification.code_hash,
        code_digest(verification, code),
    ):
        # Preserve failed attempts when returning validation errors.
        verification.attempts += 1
        verification.save(update_fields=["attempts"])

        remaining = (
            settings.OTP_MAX_ATTEMPTS - verification.attempts
        )

        return None, (
            f"Incorrect code. {remaining} attempts remaining."
            if remaining
            else "Too many incorrect attempts. Request a new code."
        )

    verification.code_hash = ""
    verification.nonce = ""
    verification.verified_at = now

    verification.save(
        update_fields=["code_hash", "nonce", "verified_at"]
    )

    user.is_active = True
    user.save(update_fields=["is_active"])

    return user, None