from datetime import timedelta

from django.contrib.auth import get_user_model
from django.contrib.auth.models import Group
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.utils import timezone

from apps.dashboard.services.platform import get_platform_settings
from apps.notifications.services.events import (
    organizer_application_approved,
    organizer_application_rejected,
    organizer_application_submitted,
    organizer_role_revoked,
)
from .models import OrganizerApplication, Profile

User = get_user_model()


def is_organizer(user):
    return user.groups.filter(name="Organizers").exists()


def require_administrator(user):
    is_admin = (
        user.is_superuser
        or user.groups.filter(name="Administrator").exists()
    )

    if (
        not user.is_active
        or not is_admin
        or not user.has_perm("accounts.review_organizer_application")
    ):
        raise PermissionDenied(
            "You cannot review organizer applications."
        )


def calculate_age(date_of_birth):
    today = timezone.localdate()

    return (
        today.year
        - date_of_birth.year
        - (
            (today.month, today.day)
            < (date_of_birth.month, date_of_birth.day)
        )
    )


def get_cooldown_end(user):
    last_rejection = OrganizerApplication.objects.filter(
        user=user,
        status=OrganizerApplication.Status.REJECTED,
        reviewed_at__isnull=False,
    ).order_by("-reviewed_at").first()

    if not last_rejection:
        return None

    return last_rejection.reviewed_at + timedelta(
        days=get_platform_settings().organizer_cooldown_days
    )


def get_organizer_requirements(user):
    profile = Profile.objects.filter(user=user).first()

    platform = get_platform_settings()
    minimum_age = platform.organizer_minimum_age

    is_player = user.groups.filter(name="Player").exists()

    is_admin = (
        user.is_superuser
        or user.groups.filter(name="Administrator").exists()
    )

    valid_age = bool(
        profile
        and profile.date_of_birth
        and calculate_age(profile.date_of_birth) >= minimum_age
    )

    completed_profile = bool(
        profile
        and profile.gaming_name.strip()
        and profile.country.strip()
        and profile.bio.strip()
    )

    has_discord = bool(
        profile and profile.discord_username.strip()
    )

    if not platform.organizer_profile_required:
        completed_profile = True

    if not platform.organizer_discord_required:
        has_discord = True

    return [
        {
            "label": "Active player account",
            "completed": user.is_active and is_player and not is_admin,
            "error": "Only active player accounts can apply.",
        },
        {
            "label": f"At least {minimum_age} years old",
            "completed": valid_age,
            "error": f"You must be at least {minimum_age} years old.",
        },
        {
            "label": "Completed gaming profile",
            "completed": completed_profile,
            "error": "Please complete your gaming name, country and bio.",
        },
        {
            "label": "Discord username provided",
            "completed": has_discord,
            "error": "Please provide your Discord username.",
        },
        {
            "label": "Not already an organizer",
            "completed": not is_organizer(user),
            "error": "You are already an organizer.",
        },
    ]


def validate_organizer_eligibility(user):
    for requirement in get_organizer_requirements(user):
        if not requirement["completed"]:
            raise ValidationError(requirement["error"])


def validate_new_application(user):
    if not get_platform_settings().organizer_applications_enabled:
        raise ValidationError(
            "Organizer applications are temporarily disabled."
        )

    validate_organizer_eligibility(user)

    pending_exists = OrganizerApplication.objects.filter(
        user=user,
        status=OrganizerApplication.Status.PENDING,
    ).exists()

    if pending_exists:
        raise ValidationError(
            "You already have a pending application."
        )

    cooldown_end = get_cooldown_end(user)

    if cooldown_end and timezone.now() < cooldown_end:
        available_date = timezone.localtime(
            cooldown_end
        ).strftime("%d %B %Y, %I:%M %p")

        raise ValidationError(
            f"You can apply again on {available_date}."
        )


@transaction.atomic
def submit_organizer_application(user, reason, experience=""):
    user = User.objects.select_for_update().get(pk=user.pk)

    validate_new_application(user)

    application = OrganizerApplication(
        user=user,
        reason=reason.strip(),
        experience=experience.strip(),
        status=OrganizerApplication.Status.PENDING,
    )

    application.full_clean()
    application.save()

    organizer_application_submitted(application)

    return application


@transaction.atomic
def edit_organizer_application(
    user, application_id, reason, experience=""
):
    user = User.objects.select_for_update().get(pk=user.pk)

    application = OrganizerApplication.objects.select_for_update().get(
        pk=application_id,
        user=user,
    )

    if application.status != OrganizerApplication.Status.PENDING:
        raise ValidationError(
            "Only pending applications can be edited."
        )

    validate_organizer_eligibility(user)

    application.reason = reason.strip()
    application.experience = experience.strip()

    application.full_clean()
    application.save()

    return application


@transaction.atomic
def cancel_organizer_application(user, application_id):
    user = User.objects.select_for_update().get(pk=user.pk)

    application = OrganizerApplication.objects.select_for_update().get(
        pk=application_id,
        user=user,
    )

    if application.status != OrganizerApplication.Status.PENDING:
        raise ValidationError(
            "Only pending applications can be cancelled."
        )

    # Preserve cancelled applications in the user's history.
    application.status = OrganizerApplication.Status.CANCELLED
    application.save(update_fields=["status"])

    return application


@transaction.atomic
def review_organizer_application(
    application_id,
    administrator,
    decision,
    admin_note="",
):
    require_administrator(administrator)

    allowed_decisions = [
        OrganizerApplication.Status.APPROVED,
        OrganizerApplication.Status.REJECTED,
    ]

    if decision not in allowed_decisions:
        raise ValidationError(
            "Invalid application decision."
        )

    applicant_id = OrganizerApplication.objects.values_list(
        "user_id",
        flat=True,
    ).get(pk=application_id)

    # Keep lock ordering consistent across application operations.
    applicant = User.objects.select_for_update().get(
        pk=applicant_id
    )

    application = OrganizerApplication.objects.select_for_update().get(
        pk=application_id
    )

    if applicant.pk == administrator.pk:
        raise PermissionDenied(
            "You cannot review your own application."
        )

    if application.status != OrganizerApplication.Status.PENDING:
        raise ValidationError(
            "This application has already been processed."
        )

    admin_note = admin_note.strip()

    if (
        decision == OrganizerApplication.Status.REJECTED
        and not admin_note
    ):
        raise ValidationError(
            "A rejection reason is required."
        )

    if decision == OrganizerApplication.Status.APPROVED:
        validate_organizer_eligibility(applicant)

        organizer_group = Group.objects.get(name="Organizers")
        applicant.groups.add(organizer_group)

    application.status = decision
    application.admin_note = admin_note
    application.reviewed_by = administrator
    application.reviewed_at = timezone.now()

    application.full_clean()
    application.save()

    if decision == OrganizerApplication.Status.APPROVED:
        organizer_application_approved(application)
    else:
        organizer_application_rejected(application)

    return application


@transaction.atomic
def revoke_organizer_role(user, administrator):
    require_administrator(administrator)

    user = User.objects.select_for_update().get(pk=user.pk)

    organizer_group = Group.objects.get(name="Organizers")

    if user.groups.filter(pk=organizer_group.pk).exists():
        user.groups.remove(organizer_group)
        if not user.is_superuser and not user.groups.filter(name__in=["Administrator", "Moderator"]).exists():
            user.groups.add(Group.objects.get(name="Player"))

        organizer_role_revoked(user)

    return user