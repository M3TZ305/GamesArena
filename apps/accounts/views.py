from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import IntegrityError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods, require_POST

from .forms import OrganizerApplicationForm
from .models import OrganizerApplication
from .services import (
    cancel_organizer_application,
    edit_organizer_application,
    get_cooldown_end,
    get_organizer_requirements,
    is_organizer,
    submit_organizer_application,
    validate_organizer_eligibility,
)


def get_application_context(user):
    requirements = get_organizer_requirements(user)

    pending_application = OrganizerApplication.objects.filter(
        user=user,
        status=OrganizerApplication.Status.PENDING,
    ).first()

    cooldown_end = get_cooldown_end(user)

    cooldown_active = bool(
        cooldown_end and timezone.now() < cooldown_end
    )

    requirements.extend([
        {
            "label": "No pending application",
            "completed": pending_application is None,
            "error": "You already have a pending application.",
        },
        {
            "label": "No active cooldown",
            "completed": not cooldown_active,
            "error": "Your application cooldown is still active.",
        },
    ])

    return {
        "requirements": requirements,
        "pending_application": pending_application,
        "cooldown_end": cooldown_end,
        "cooldown_active": cooldown_active,
        "can_apply": all(
            item["completed"] for item in requirements
        ),
        "is_organizer": is_organizer(user),
        "completed_requirements": sum(
            item["completed"] for item in requirements
        ),
    }


@login_required(login_url="/accounts/login/")
def organizer_overview(request):
    context = get_application_context(request.user)

    return render(
        request,
        "accounts/organizer/overview.html",
        context,
    )


@login_required(login_url="/accounts/login/")
@require_http_methods(["GET", "POST"])
def organizer_apply(request):
    context = get_application_context(request.user)

    if not context["can_apply"]:
        messages.warning(
            request,
            "You do not currently meet the application requirements.",
        )
        return redirect("accounts:organizer_overview")

    form = OrganizerApplicationForm(
        request.POST if request.method == "POST" else None
    )

    if request.method == "POST" and form.is_valid():
        try:
            submit_organizer_application(
                user=request.user,
                reason=form.cleaned_data["reason"],
                experience=form.cleaned_data["experience"],
            )

        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))

        except IntegrityError:
            form.add_error(
                None,
                "Unable to submit the application. Please try again.",
            )

        else:
            messages.success(
                request,
                "Your organizer application has been submitted.",
            )
            return redirect("accounts:organizer_applications")

    context.update({
        "form": form,
        "is_edit": False,
    })

    return render(
        request,
        "accounts/organizer/application_form.html",
        context,
    )


@login_required(login_url="/accounts/login/")
def organizer_applications(request):
    applications = OrganizerApplication.objects.filter(
        user=request.user
    ).order_by("-created_at")

    paginator = Paginator(applications, 10)
    page_obj = paginator.get_page(request.GET.get("page"))

    context = get_application_context(request.user)

    context.update({
        "applications": page_obj.object_list,
        "page_obj": page_obj,
    })

    return render(
        request,
        "accounts/organizer/applications.html",
        context,
    )


@login_required(login_url="/accounts/login/")
@require_http_methods(["GET", "POST"])
def organizer_application_edit(request, pk):
    application = get_object_or_404(
        OrganizerApplication,
        pk=pk,
        user=request.user,
    )

    if application.status != OrganizerApplication.Status.PENDING:
        messages.error(
            request,
            "Only pending applications can be edited.",
        )
        return redirect("accounts:organizer_applications")

    try:
        validate_organizer_eligibility(request.user)
    except ValidationError as error:
        messages.error(request, " ".join(error.messages))
        return redirect("accounts:organizer_applications")

    form = OrganizerApplicationForm(
        request.POST if request.method == "POST" else None,
        instance=application,
    )

    if request.method == "POST" and form.is_valid():
        try:
            edit_organizer_application(
                user=request.user,
                application_id=application.pk,
                reason=form.cleaned_data["reason"],
                experience=form.cleaned_data["experience"],
            )

        except ValidationError as error:
            form.add_error(None, " ".join(error.messages))

        else:
            messages.success(
                request,
                "Your application has been updated.",
            )
            return redirect("accounts:organizer_applications")

    return render(
        request,
        "accounts/organizer/application_form.html",
        {
            "form": form,
            "application": application,
            "is_edit": True,
        },
    )


@login_required(login_url="/accounts/login/")
@require_POST
def organizer_application_cancel(request, pk):
    application = get_object_or_404(
        OrganizerApplication,
        pk=pk,
        user=request.user,
    )

    try:
        cancel_organizer_application(
            user=request.user,
            application_id=application.pk,
        )

    except ValidationError as error:
        messages.error(request, " ".join(error.messages))

    else:
        messages.success(
            request,
            "Your application has been cancelled.",
        )

    return redirect("accounts:organizer_applications")
