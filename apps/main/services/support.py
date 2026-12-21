from smtplib import SMTPException

from boto3.exceptions import S3UploadFailedError
from botocore.exceptions import BotoCoreError, ClientError
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.urls import reverse

from apps.dashboard.permissions import get_dashboard_role
from apps.notifications.services.in_app import create_notification
from ..models import Ticket


STORAGE_ERRORS = (OSError, BotoCoreError, ClientError, S3UploadFailedError)


def review_scope(user):
    role = get_dashboard_role(user)
    if role in {"administrator", "moderator"} and user.has_perm("dashboard.view_report"):
        return role
    return None


def ticket_nav_label(user):
    if not user.is_authenticated or not user.is_active:
        return None
    role = review_scope(user)
    if role == "administrator":
        return "Support Management"
    if role == "moderator":
        return "Support Tickets"
    if Ticket.objects.filter(owner=user).exists():
        return "My Tickets"
    return None


def accessible_tickets(user):
    tickets = Ticket.objects.all()
    role = review_scope(user)
    if role == "administrator":
        return tickets
    allowed = Q(owner=user)
    if role == "moderator":
        allowed |= Q(category=Ticket.Category.GENERAL)
    return tickets.filter(allowed)


def ticket_notice(user, ticket, title):
    create_notification(
        recipient=user, title=title,
        message=f"{ticket.reference} · {ticket.get_status_display()}. Open the request for details.",
        mandatory=True, url=reverse("dashboard:ticket", args=[ticket.pk]),
    )


@transaction.atomic
def submit_ticket(form):
    ticket = form.save()
    if ticket.owner_id:
        ticket_notice(ticket.owner, ticket, "Support request received")
    groups = ["Administrator"]
    if ticket.category == Ticket.Category.GENERAL:
        groups.append("Moderator")
    staff = get_user_model().objects.filter(
        Q(is_superuser=True) | Q(groups__name__in=groups), is_active=True,
    ).exclude(pk=ticket.owner_id).distinct().prefetch_related("groups")
    for user in staff:
        if review_scope(user):
            ticket_notice(user, ticket, "New support request")
    return ticket


def email_update(request, update):
    ticket = update.ticket
    try:
        sent = send_mail(
            f"GameArena support · {ticket.reference}",
            f"Your request {ticket.reference} is now {ticket.get_status_display()}.\n\n{update.message}",
            None, [ticket.guest_email],
        )
    except (SMTPException, OSError):
        sent = False
    if sent:
        update.email_sent = True
        update.save(update_fields=["email_sent"])
    else:
        messages.warning(request, "Update saved. Email delivery failed. Retry from the request.")


def save_update(request, form):
    update = form.save(commit=False)
    update.author = request.user
    ticket = update.ticket
    ticket.status = update.status
    ticket.save(update_fields=["status", "updated"])
    update.save()
    if ticket.owner_id:
        ticket_notice(ticket.owner, ticket, "Support request updated")
    else:
        transaction.on_commit(lambda: email_update(request, update))
