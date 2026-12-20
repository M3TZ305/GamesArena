import logging
import os
import sys
from threading import Event, Lock, Thread

from django.apps import AppConfig
from django.conf import settings
from django.db import DatabaseError, connections
from django.utils import timezone

logger = logging.getLogger(__name__)


def local_reminders(stop):
    from .management.commands.notify_reminders import deliver

    while not stop.is_set():
        try:
            count = deliver(timezone.now(), email=False)
            if count:
                logger.info("Processed %s local reminders", count)
        except (DatabaseError, OSError, RuntimeError):
            logger.exception("Local reminders failed. Retrying in one minute.")
        finally:
            connections.close_all()
        stop.wait(60)


class NotificationsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "apps.notifications"
    verbose_name = "Notifications"

    def ready(self):
        # Run only in the serving process, never in tests, migrations or production.
        if not settings.DEBUG or sys.argv[1:2] != ["runserver"]:
            return
        if "--noreload" not in sys.argv and os.environ.get("RUN_MAIN") != "true":
            return
        if os.environ.get("ARENA_LOCAL_REMINDERS", "1") == "0":
            return
        from django.core.signals import request_started

        # Wait for the first request so startup checks finish before database access.
        lock = Lock()

        def start_once(**kwargs):
            with lock:
                if hasattr(self, "reminder_stop"):
                    return
                self.reminder_stop = Event()
                Thread(target=local_reminders, args=(self.reminder_stop,),
                       name="arena-local-reminders", daemon=True).start()
                request_started.disconnect(dispatch_uid="arena.local.reminders")

        request_started.connect(start_once, weak=False, dispatch_uid="arena.local.reminders")
