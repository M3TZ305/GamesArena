import hashlib
import json
import uuid

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.paginator import Paginator
from django.db import transaction
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from ..announcement_forms import AnnouncementForm, scope
from ..models import Announcement
from ..services.announcements import deliver, destination, plan


def visible(user):
    role = scope(user)[0]
    rows = Announcement.objects.select_related("author")
    return rows if role == "administrator" else rows.filter(author=user)


@never_cache
@login_required
@require_GET
def center(request):
    tabs = Announcement.Status.choices
    tab = request.GET.get("tab", "sent")
    if tab not in dict(tabs):
        tab = "sent"
    rows = visible(request.user).filter(status=tab)
    query = request.GET.get("q", "").strip()[:100]
    if query:
        rows = rows.filter(payload__title__icontains=query)
    if tab == "scheduled":
        rows = rows.order_by("scheduled_at")
    elif tab == "sent":
        rows = rows.order_by("-sent_at")
    return render(request, "dashboard/announcements/center.html", {
        "active_page": "notifications", "tabs": tabs, "tab": tab, "query": query,
        "page": Paginator(rows, 15).get_page(request.GET.get("page")),
    })


@login_required
@require_POST
def cancel(request, pk):
    changed = visible(request.user).filter(pk=pk, status="scheduled").update(status="cancelled")
    messages.info(request, "Schedule cancelled." if changed else "This schedule is no longer available.")
    return redirect(reverse("dashboard:announcements") + "?tab=scheduled")


def error(message):
    return JsonResponse({"error": message}, status=422)


def submitted(post):
    fields = AnnouncementForm.base_fields
    return {key: post.getlist(key) if key in ("users", "teams", "games") else post[key]
            for key in fields if key in post}


@never_cache
@login_required
@require_http_methods(["GET", "POST"])
@transaction.atomic
def compose(request):
    actor = request.user
    rows = visible(actor)
    source = request.GET.get("source", "")
    if source and (not source.isdecimal() or len(source) > 18):
        return error("Invalid announcement.")
    original = get_object_or_404(rows.select_for_update(of=("self",)), pk=source) if source else None
    if request.method == "GET":
        form = AnnouncementForm(actor, initial=original.payload if original else {})
        events = {e.pk: {"name": e.title, "game": e.game.name,
                         "start": timezone.localtime(e.start_date).strftime("%d %b %Y, %H:%M Riyadh"),
                         "opening": timezone.localtime(e.registration_start).strftime("%d %b %Y, %H:%M Riyadh")}
                  for e in form.fields["event"].queryset}
        return render(request, "dashboard/announcements/compose.html", {
            "form": form, "events": events, "action_url": request.get_full_path(),
        })

    intent = request.POST.get("intent")
    payload = submitted(request.POST)
    if intent in ("count", "draft"):
        for name in ("message", "title"):
            if not payload.get(name, "").strip():
                payload[name] = "Untitled draft" if name == "title" else "Draft"
        if intent == "count":
            payload.update(timing="now", link="none", kind="general", delivery="in_app")
    form = AnnouncementForm(actor, payload)
    if not form.is_valid():
        return error(" ".join(f"{form.fields[k].label or k.title() if k in form.fields else ''} · {msg}"
                              for k, errors in form.errors.items() for msg in errors))
    data = form.cleaned_data
    app, mail, matched = plan(data)
    mail_ids = [user.pk for user in mail]
    recipients = sorted(set(app).union(mail_ids))
    label = form.audience_label()
    if intent == "count":
        return JsonResponse({"count": matched})
    if intent != "draft" and not recipients:
        return error("No eligible recipients. Check delivery preferences. Demo players cannot receive email.")

    # Tie approval to this author, exact content, delivery time and eligible accounts.
    snapshot = [actor.pk, source, payload, app, mail_ids, str(form.send_at), destination(data)]
    fingerprint = hashlib.sha256(json.dumps(snapshot, sort_keys=True).encode()).hexdigest()
    if intent == "preview":
        token = signing.dumps([fingerprint, str(uuid.uuid4())], salt="announcement-preview")
        return JsonResponse({
            "token": token, "audience": label, "matched": matched, "count": len(recipients),
            "app": len(app), "mail": len(mail), "link": destination(data),
            "time": timezone.localtime(form.send_at).strftime("%d %b %Y, %H:%M Riyadh") if form.send_at else "Now",
        })
    submission = uuid.uuid4()
    if intent == "send":
        try:
            digest, submission = signing.loads(request.POST.get("token", ""), salt="announcement-preview", max_age=900)
        except signing.BadSignature:
            return error("Preview the announcement again before sending.")
        if digest != fingerprint:
            return error("The message or audience changed. Preview again.")
        if data["audience"] == "all" and request.POST.get("confirm_all") != "on":
            return error("Confirm that this announcement is for everyone.")
    elif intent != "draft":
        return error("Choose a valid action.")

    status = "draft" if intent == "draft" else ("scheduled" if form.send_at else "sent")
    if Announcement.objects.filter(submission=submission).exists():
        return error("Already submitted. Check the announcement history.")
    values = dict(author=actor, payload=submitted(request.POST), audience_label=label,
                  status=status, recipients=recipients, scheduled_at=form.send_at)
    if original and original.status == "draft" and original.author_id == actor.pk:
        row = original
        for key, value in values.items():
            setattr(row, key, value)
        row.submission = submission
        row.save()
        created = True
    else:
        row, created = Announcement.objects.get_or_create(submission=submission, defaults=values)
    if created and status == "sent":
        deliver(row, form, app, mail)
    messages.success(request, {"sent": "Announcement processed.", "scheduled": "Announcement scheduled.",
                               "draft": "Draft saved."}[status])
    return JsonResponse({"redirect": reverse("dashboard:announcements") + "?tab=" + status})
