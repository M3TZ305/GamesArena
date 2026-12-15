from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponseBadRequest, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.template.loader import render_to_string
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_protect
from django.views.decorators.http import require_GET, require_POST

from .models import Notification
from .services.in_app import (
    delete_notification,
    get_notifications,
    get_unread_count,
    mark_all_as_read,
    mark_as_read,
    mark_as_unread,
    validate_notification_url,
)


@never_cache
@login_required
@require_GET
def notification_list(request):
    notifications = get_notifications(request.user)

    total_count = notifications.count()
    unread_count = get_unread_count(request.user)

    category = request.GET.get("category", "")
    status = request.GET.get("status", "")
    search = request.GET.get("q", "").strip()[:150]
    sort = request.GET.get("sort", "newest")

    if category not in Notification.Category.values:
        category = ""

    if status not in {"read", "unread"}:
        status = ""

    if sort not in {"newest", "oldest"}:
        sort = "newest"

    if category:
        notifications = notifications.filter(
            category=category
        )

    if status == "unread":
        notifications = notifications.filter(
            read_at__isnull=True
        )

    elif status == "read":
        notifications = notifications.filter(
            read_at__isnull=False
        )

    if search:
        notifications = notifications.filter(
            Q(title__icontains=search)
            | Q(message__icontains=search)
        )

    if sort == "oldest":
        notifications = notifications.order_by(
            "created_at", "pk"
        )

    else:
        notifications = notifications.order_by(
            "-created_at", "-pk"
        )

    page_obj = Paginator(
        notifications,
        15,
    ).get_page(request.GET.get("page"))

    return render(
        request,
        "notifications/notification_list.html",
        {
            "page_obj": page_obj,
            "categories": Notification.Category.choices,
            "category": category,
            "status": status,
            "search": search,
            "sort": sort,
            "total_count": total_count,
            "unread_count": unread_count,
            "read_count": total_count - unread_count,
        },
    )


@never_cache
@login_required
@require_GET
def dropdown(request):
    notifications = get_notifications(request.user)

    if request.GET.get("status") == "unread":
        notifications = notifications.filter(
            read_at__isnull=True
        )

    html = render_to_string(
        "notifications/includes/dropdown_items.html",
        {
            "notifications": notifications[:5],
        },
        request=request,
    )

    return JsonResponse({
        "success": True,
        "unread_count": get_unread_count(request.user),
        "html": html,
    })


@never_cache
@login_required
@csrf_protect
@require_POST
def notification_action(request, operation, pk=None):
    user = request.user
    destination = ""

    if pk is None:
        if operation == "read-all":
            mark_all_as_read(user)

        elif operation == "delete-read":
            get_notifications(user).filter(
                read_at__isnull=False
            ).delete()

        else:
            return HttpResponseBadRequest(
                "Invalid notification action."
            )

    else:
        notification = get_object_or_404(
            get_notifications(user),
            pk=pk,
        )

        if operation == "open":
            mark_as_read(user, notification.pk)

            try:
                destination = validate_notification_url(
                    notification.url
                )
            except ValidationError:
                destination = ""

        elif operation == "read":
            mark_as_read(user, notification.pk)

        elif operation == "unread":
            mark_as_unread(user, notification.pk)

        elif operation == "delete":
            delete_notification(user, notification.pk)

        else:
            return HttpResponseBadRequest(
                "Invalid notification action."
            )

    if (
        request.headers.get("X-Requested-With")
        == "XMLHttpRequest"
    ):
        return JsonResponse({
            "success": True,
            "unread_count": get_unread_count(user),
            "redirect_to": destination,
        })

    return redirect(
        destination or reverse("notifications:list")
    )