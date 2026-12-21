from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods

from apps.main.forms import UpdateForm
from apps.main.models import Ticket
from apps.main.services.support import STORAGE_ERRORS, accessible_tickets, email_update, review_scope, save_update


def valid_pk(value):
    if not value.isascii() or not value.isdigit() or len(value) > 19 or int(value) > 2**63 - 1:
        raise Http404
    return int(value)


@never_cache
@login_required
@require_GET
def tickets(request):
    results = accessible_tickets(request.user)
    status = request.GET.get("status", "")
    query = request.GET.get("q", "").strip()[:100]
    if status in Ticket.Status.values:
        results = results.filter(status=status)
    if query:
        match = Q(subject__icontains=query)
        number = query.upper().removeprefix("GA-")
        if number.isascii() and number.isdigit() and len(number) <= 18:
            match |= Q(pk=int(number))
        results = results.filter(match)
    return render(request, "dashboard/tickets.html", {
        "active_page": "support", "reviewer": review_scope(request.user),
        "page_obj": Paginator(results, 15).get_page(request.GET.get("page")),
        "statuses": Ticket.Status.choices, "status": status, "query": query,
    })


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def ticket(request, pk):
    results = accessible_tickets(request.user)
    if request.method == "POST":
        results = results.select_for_update()
    item = get_object_or_404(results, pk=valid_pk(str(pk)))
    manage = (item.owner_id != request.user.pk and review_scope(request.user)
              and request.user.has_perm("dashboard.change_report"))
    if request.method == "POST":
        if not manage:
            raise PermissionDenied
        if "retry" in request.POST and not item.owner_id:
            update = get_object_or_404(item.updates, pk=valid_pk(request.POST["retry"]), email_sent=False)
            transaction.on_commit(lambda: email_update(request, update))
            return redirect("dashboard:ticket", pk=pk)
        if item.status == Ticket.Status.CLOSED:
            raise PermissionDenied
        form = UpdateForm(request.POST, ticket=item)
        if form.is_valid():
            save_update(request, form)
            messages.success(request, "Support request updated.")
            return redirect("dashboard:ticket", pk=pk)
    else:
        form = UpdateForm(ticket=item) if manage and item.status != Ticket.Status.CLOSED else None
    return render(request, "dashboard/ticket.html", {
        "active_page": "support", "ticket": item, "form": form, "manage": manage,
    })


@never_cache
@login_required
@require_GET
def attachment(request, pk):
    item = get_object_or_404(accessible_tickets(request.user), pk=valid_pk(str(pk)))
    if not item.attachment:
        raise Http404
    try:
        return FileResponse(item.attachment.open("rb"), as_attachment=True, content_type="application/octet-stream")
    except FileNotFoundError as exc:
        raise Http404 from exc
    except STORAGE_ERRORS:
        messages.error(request, "The screenshot is unavailable. Please try again later.")
        return redirect("dashboard:ticket", pk=pk)
