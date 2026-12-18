from django.contrib.auth.decorators import login_required
from django.core.exceptions import ObjectDoesNotExist, PermissionDenied, ValidationError
from django.contrib import messages
from django.db import transaction
from django.core.paginator import Paginator
from django.db.models import Count, Max, Q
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

from .services.inbox import actionable, prepare, respond, sections


def filtered(request):
    notifications = get_notifications(request.user)
    category = request.GET.get("category", "")
    status = request.GET.get("status", "")
    search = request.GET.get("q", "").strip()[:150]
    sort = request.GET.get("sort", "newest")

    if category not in Notification.Category.values:
        category = ""

    if status not in {"read", "unread", "action"}:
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

    if status == "action":
        notifications = notifications.filter(actionable(request.user))
    return notifications, dict(category=category, status=status, search=search, sort=sort)


@never_cache
@login_required
@require_GET
def notification_list(request):
    rows, context = filtered(request)
    page = Paginator(rows, 15).get_page(request.GET.get("page"))
    all_rows = get_notifications(request.user)
    context.update(page_obj=page, categories=Notification.Category.choices,
        groups=sections(prepare(page.object_list, request.user)),
        total=all_rows.count(), unread=get_unread_count(request.user),
        required=all_rows.filter(actionable(request.user)).count(),
        filtered_read=rows.filter(read_at__isnull=False).count(),
        all_read=all_rows.filter(read_at__isnull=False).count())
    template = "notifications/includes/results.html" if request.headers.get("X-Inbox") else "notifications/notification_list.html"
    return render(request, template, context)


@never_cache
@login_required
@require_GET
def dropdown(request):
    rows = get_notifications(request.user)
    counts = rows.aggregate(total=Count("pk"), newest=Max("pk"), unread=Count("pk",filter=Q(read_at=None)))
    data = {"success":True, "unread_count":counts["unread"], "version":list(counts.values())}
    if request.GET.get("track") == "1":
        data["version"].append(rows.filter(actionable(request.user)).count())
    if request.GET.get("status") != "count":
        selected, _ = filtered(request)
        data["html"] = render_to_string("notifications/includes/dropdown_items.html",
            {"notifications":prepare(selected[:5], request.user)}, request=request)
    return JsonResponse(data)


@never_cache
@login_required
@csrf_protect
@require_POST
@transaction.atomic
def notification_action(request, operation, pk=None):
    user = request.user
    rows = get_notifications(user)
    destination = ""
    feedback = ""
    try:
        if pk is None:
            if operation == "read-all":
                updated = mark_all_as_read(user)
                feedback = "All notifications marked as read." if updated else "No unread notifications."
            elif operation == "delete-selected":
                ids = request.POST.getlist("selected")
                if not 1 <= len(ids) <= 15 or any(not x.isascii() or not x.isdigit() or len(x)>18 for x in ids):
                    raise ValidationError("Select one or more notifications.")
                deleted, _ = filtered(request)[0].filter(pk__in=ids).delete()
                if not deleted:
                    raise ValidationError("No selected notifications are available. Refresh your inbox.")
                feedback = f"Deleted {deleted} notification{'s' if deleted != 1 else ''}."
            elif operation in ("delete-read", "delete-all-read"):
                chosen = rows if operation == "delete-all-read" else filtered(request)[0]
                chosen = chosen.filter(read_at__isnull=False)
                if str(chosen.count()) != request.POST.get("expected"):
                    raise ValidationError("Your inbox changed. Refresh before deleting.")
                deleted, _ = chosen.delete()
                feedback = f"Deleted {deleted} read notification{'s' if deleted != 1 else ''}."
            else:
                return HttpResponseBadRequest()
        else:
            notice = get_object_or_404(rows.select_for_update(), pk=pk)
            if operation == "open":
                destination = validate_notification_url(notice.url)
                mark_as_read(user, pk)
            elif operation == "respond":
                feedback = respond(user, notice, request.POST)
                rows.filter(pk=pk).update(handled=True)
                mark_as_read(user, pk)
            elif operation == "read":
                mark_as_read(user, pk)
                feedback = "Notification marked as read."
            elif operation == "unread":
                mark_as_unread(user, pk)
                feedback = "Notification marked as unread."
            elif operation == "delete":
                delete_notification(user, pk)
                feedback = "Notification deleted."
            else:
                return HttpResponseBadRequest()
    except (ValidationError, ObjectDoesNotExist, PermissionDenied) as exc:
        transaction.set_rollback(True)
        error = exc.messages[0] if isinstance(exc, ValidationError) else "Action unavailable."
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return JsonResponse({"error":error}, status=409)
        messages.error(request, error)
    if request.headers.get("X-Requested-With") == "XMLHttpRequest":
        return JsonResponse({"success":True, "unread_count":get_unread_count(user),
                             "redirect_to":destination, "message":feedback})
    if feedback:
        messages.success(request, feedback)
    return redirect(destination or reverse("notifications:list", query=request.GET))
