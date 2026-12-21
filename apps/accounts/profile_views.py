from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.contrib.auth.views import redirect_to_login
from django.db import transaction
from django.db.models import Count, F, Q
from django.http import JsonResponse
from django.shortcuts import redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from apps.matches.services.performance import performance
from apps.teams.models import PlayerCard

from .models import EmailVerification, Profile, User
from .profile_forms import ProfileEditForm
from .services import get_organizer_requirements


def get_account_role(user):
    groups = set(
        user.groups.values_list("name", flat=True)
    )

    if user.is_superuser or "Administrator" in groups:
        return "Administrator"

    if "Moderator" in groups:
        return "Moderator"

    if "Organizers" in groups:
        return "Organizer"

    if "Player" in groups:
        return "Player"

    return "Member"


def get_profile_completion(user, profile, staff=False):
    fields = {
        "First name": user.first_name,
        "Last name": user.last_name,
        "Date of birth": profile.date_of_birth,
        "Country": profile.country,
        "Biography": profile.bio,
        "Gaming name": profile.gaming_name,
        "Discord username": profile.discord_username,
        "Steam profile": profile.steam_profile,
        "Profile picture": profile.avatar or profile.avatar_logo != "default",
        "Cover image": profile.cover_image or profile.season_art,
    }

    if staff:
        fields.pop("Steam profile")

    completed = sum(
        bool(value) for value in fields.values()
    )

    return {
        "percentage": round(completed / len(fields) * 100),
        "missing": [
            name for name, value in fields.items()
            if not value
        ],
    }


def get_gaming_stats(user):
    appearances = user.appearances.filter(
        entry__tournament__is_suspended=False,
        entry__status="accepted",
        entry__tournament__status__in=[
            "ongoing",
            "completed",
        ],
    )

    tournament_count = appearances.values(
        "entry__tournament_id"
    ).distinct().count()

    titles = appearances.filter(
        entry__tournament__status="completed",
        entry__tournament__winner_id=F("entry__team_id"),
    ).values(
        "entry__tournament_id"
    ).distinct().count()

    return {
        "teams": user.teams.count(),
        "tournaments": tournament_count,
        "titles": titles,
        "games": user.game_profiles.count(),
    }


def staff_statistics(user, role):
    if role == "Organizer":
        counts = user.events.aggregate(
            hosted=Count("pk"), games=Count("game", distinct=True),
            live=Count("pk", filter=Q(status="ongoing", is_suspended=False)),
            finished=Count("pk", filter=Q(status="completed")),
        )
        return [
            ("trophy", counts["hosted"], "Hosted"), ("controller", counts["games"], "Games"),
            ("broadcast", counts["live"], "Live"), ("check-circle", counts["finished"], "Completed"),
        ]

    from apps.dashboard.models import Report
    from apps.main.models import TicketUpdate
    from apps.tournaments.models import Contest

    rows = []
    if user.has_perm("dashboard.view_report"):
        rows.extend([
            ("flag", Report.objects.filter(status="open").count(), "Open reports"),
            ("check-circle", Report.objects.filter(reviewer=user).count(), "My reviews"),
            ("headset", TicketUpdate.objects.filter(author=user).values("ticket").distinct().count(), "Tickets handled"),
        ])
    if user.has_perm("tournaments.view_contest"):
        rows.append(("shield-check", Contest.objects.filter(reviewer=None).exclude(dispute="").count(), "Disputes"))
    return rows


def get_profile_context(user, profile=None, card=None, form=None):
    if profile is None:
        profile = (
            Profile.objects.filter(user=user).first()
            or Profile(user=user)
        )

    if card is None:
        card = PlayerCard.objects.filter(user=user).first()

    email_verified = EmailVerification.objects.filter(
        user=user,
        email=user.email,
        verified_at__isnull=False,
    ).exists()

    if form is None:
        form = ProfileEditForm(
            user=user,
            profile=profile,
            card=card,
        )

    role = get_account_role(user)
    staff = role in {"Organizer", "Moderator"}
    return {
        "performance": performance(user) if role == "Player" else None,
        "competition_staff": staff,
        "staff_statistics": staff_statistics(user, role) if staff else [],
        "person": user,
        "profile": profile,
        "player_card": card,
        "role": role,
        "email_verified": email_verified,
        "completion": get_profile_completion(user, profile, staff),
        "stats": {} if staff else get_gaming_stats(user),
        "organizer_requirements": get_organizer_requirements(user) if role == "Player" else [],
        "form": form,
    }


@never_cache
@login_required
@require_GET
def my_profile(request):
    context = get_profile_context(request.user)

    return render(
        request,
        "accounts/profile/profile.html",
        context,
    )


@never_cache
@csrf_protect
@require_POST
def edit_profile(request):
    is_ajax = (
        request.headers.get("X-Requested-With")
        == "XMLHttpRequest"
    )

    if not request.user.is_authenticated:
        if is_ajax:
            return JsonResponse(
                {
                    "success": False,
                    "message": "Your session has expired. Please sign in again.",
                },
                status=401,
            )

        return redirect_to_login(
            reverse("accounts:profile")
        )

    with transaction.atomic():
        user = User.objects.select_for_update().get(
            pk=request.user.pk
        )

        profile = (
            Profile.objects.select_for_update()
            .filter(user=user)
            .first()
            or Profile(user=user)
        )

        card = PlayerCard.objects.filter(user=user).first()

        form = ProfileEditForm(
            request.POST,
            request.FILES,
            user=user,
            profile=profile,
            card=card,
        )

        if form.is_valid():
            profile = form.save()
            form.save_notification_preferences(user)

            if not user.competition_staff:
                card, _ = PlayerCard.objects.get_or_create(user=user)
                card.public = form.cleaned_data["public_profile"]
                card.save(update_fields=["public"])

            saved = True

        else:
            saved = False

    if not saved:
        if is_ajax:
            return JsonResponse(
                {
                    "success": False,
                    "errors": form.errors.get_json_data(),
                    "message": "Please correct the highlighted fields.",
                },
                status=400,
            )

        context = get_profile_context(
            user,
            profile=profile,
            card=card,
            form=form,
        )

        context["open_edit"] = True

        return render(
            request,
            "accounts/profile/profile.html",
            context,
            status=400,
        )

    if not is_ajax:
        messages.success(
            request,
            "Your profile has been updated successfully.",
        )

        return redirect("accounts:profile")

    context = get_profile_context(
        user,
        profile=profile,
        card=card,
    )

    profile_html = render_to_string(
        "accounts/profile/includes/profile_content.html",
        context,
        request=request,
    )

    fields_html = render_to_string(
        "accounts/profile/includes/edit_fields.html",
        context,
        request=request,
    )

    return JsonResponse({
        "success": True,
        "message": "Your profile has been updated successfully.",
        "profile_html": profile_html,
        "fields_html": fields_html,
    })