from django.contrib import admin, messages
from django.contrib.auth.admin import UserAdmin
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.decorators import method_decorator
from django.utils.html import format_html
from django.views.decorators.http import require_http_methods

from .forms import OrganizerReviewForm
from .models import OrganizerApplication, Profile, User
from .services import (
    calculate_age,
    get_organizer_requirements,
    is_organizer,
    require_administrator,
    review_organizer_application,
    revoke_organizer_role,
)

admin.site.register(User, UserAdmin)


@admin.register(Profile)
class ProfileAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "gaming_name",
        "country",
    )

    search_fields = (
        "user__username",
        "user__email",
        "gaming_name",
    )

    list_filter = ("country",)


@admin.register(OrganizerApplication)
class OrganizerApplicationAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "status",
        "created_at",
        "reviewed_by",
        "review_action",
    )

    list_filter = (
        "status",
        "created_at",
        "reviewed_at",
    )

    search_fields = (
        "user__username",
        "user__email",
        "user__profile__gaming_name",
    )

    readonly_fields = (
        "user",
        "reason",
        "experience",
        "status",
        "admin_note",
        "reviewed_by",
        "created_at",
        "reviewed_at",
    )

    fields = readonly_fields
    list_per_page = 25
    actions = None

    def has_view_permission(self, request, obj=None):
        try:
            require_administrator(request.user)
        except PermissionDenied:
            return False

        return super().has_view_permission(request, obj)

    def has_module_permission(self, request):
        return self.has_view_permission(request)

    # Protect application history from direct modifications.
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

    def get_queryset(self, request):
        return super().get_queryset(request).select_related(
            "user",
            "user__profile",
            "reviewed_by",
        )

    def get_urls(self):
        urls = [
            path(
                "<int:application_id>/review/",
                self.admin_site.admin_view(self.review_view),
                name="accounts_organizerapplication_review",
            ),
            path(
                "<int:application_id>/revoke/",
                self.admin_site.admin_view(self.revoke_view),
                name="accounts_organizerapplication_revoke",
            ),
        ]

        return urls + super().get_urls()

    @admin.display(description="Action")
    def review_action(self, obj):
        if obj.status == OrganizerApplication.Status.PENDING:
            action = "review"
            label = "Review application"

        elif (
            obj.status == OrganizerApplication.Status.APPROVED
            and is_organizer(obj.user)
        ):
            action = "revoke"
            label = "Revoke organizer role"

        else:
            return "—"

        url = reverse(
            f"admin:accounts_organizerapplication_{action}",
            args=[obj.pk],
            current_app=self.admin_site.name,
        )

        return format_html('<a href="{}">{}</a>', url, label)

    def get_application(self, request, application_id):
        if not self.has_view_permission(request):
            raise PermissionDenied

        return get_object_or_404(
            self.get_queryset(request),
            pk=application_id,
        )

    def application_list(self):
        return reverse(
            "admin:accounts_organizerapplication_changelist",
            current_app=self.admin_site.name,
        )

    def render_review(
        self, request, application, form=None, revoke=False
    ):
        profile = getattr(application.user, "profile", None)

        age = (
            calculate_age(profile.date_of_birth)
            if profile and profile.date_of_birth
            else None
        )

        context = {
            **self.admin_site.each_context(request),
            "opts": self.model._meta,
            "title": (
                "Revoke organizer role"
                if revoke
                else "Review organizer application"
            ),
            "application": application,
            "profile": profile,
            "age": age,
            "requirements": (
                []
                if revoke
                else get_organizer_requirements(application.user)
            ),
            "form": form,
            "revoke": revoke,
            "list_url": self.application_list(),
        }

        request.current_app = self.admin_site.name

        return TemplateResponse(
            request,
            "admin/accounts/organizerapplication/review.html",
            context,
        )

    @method_decorator(require_http_methods(["GET", "POST"]))
    def review_view(self, request, application_id):
        application = self.get_application(
            request, application_id
        )

        if application.user_id == request.user.pk:
            raise PermissionDenied(
                "You cannot review your own application."
            )

        if application.status != OrganizerApplication.Status.PENDING:
            self.message_user(
                request,
                "This application has already been processed.",
                messages.WARNING,
            )

            return redirect(self.application_list())

        form = OrganizerReviewForm(
            request.POST if request.method == "POST" else None
        )

        if request.method == "POST" and form.is_valid():
            try:
                # Save the decision and audit log together.
                with transaction.atomic():
                    application = review_organizer_application(
                        application_id=application.pk,
                        administrator=request.user,
                        decision=form.cleaned_data["decision"],
                        admin_note=form.cleaned_data["admin_note"],
                    )

                    self.log_change(
                        request,
                        application,
                        f"Application {application.status}.",
                    )

            except ValidationError as error:
                form.add_error(None, " ".join(error.messages))

            else:
                self.message_user(
                    request,
                    f"Application {application.status} successfully.",
                    messages.SUCCESS,
                )

                return redirect(self.application_list())

        return self.render_review(
            request,
            application,
            form=form,
        )

    @method_decorator(require_http_methods(["GET", "POST"]))
    def revoke_view(self, request, application_id):
        application = self.get_application(
            request, application_id
        )

        if (
            application.status != OrganizerApplication.Status.APPROVED
            or not is_organizer(application.user)
        ):
            self.message_user(
                request,
                "This user has no active organizer role to revoke.",
                messages.WARNING,
            )

            return redirect(self.application_list())

        if request.method == "POST":
            with transaction.atomic():
                user = revoke_organizer_role(
                    user=application.user,
                    administrator=request.user,
                )

                self.log_change(
                    request,
                    user,
                    "Organizer role revoked.",
                )

            self.message_user(
                request,
                "Organizer role revoked successfully.",
                messages.SUCCESS,
            )

            return redirect(self.application_list())

        return self.render_review(
            request,
            application,
            revoke=True,
        )
