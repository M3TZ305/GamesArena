from django.core.exceptions import PermissionDenied

from ..models import AuditLog
from ..permissions import get_dashboard_role


def record_audit(
    *,
    actor,
    action,
    target=None,
    description="",
):
    if get_dashboard_role(actor) not in {"administrator", "moderator"}:
        raise PermissionDenied(
            "Only administrators can record administrative actions."
        )

    log = AuditLog(
        actor=actor,
        actor_username=actor.username,
        action=action,
        description=description,
    )

    if target is not None:
        log.target_type = target._meta.label_lower
        log.target_id = str(target.pk)

    log.full_clean()
    log.save()

    return log