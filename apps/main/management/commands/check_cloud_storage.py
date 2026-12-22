from uuid import uuid4

from django.apps import apps
from django.conf import settings
from django.core.files.base import ContentFile
from django.core.files.storage import storages
from django.core.management.base import BaseCommand, CommandError
from django.db.models import FileField


class Command(BaseCommand):
    help = "Verify upload routing and check both R2 buckets before a release."

    def handle(self, **options):
        if not settings.USE_R2_STORAGE:
            raise CommandError("Cloud storage is disabled.")
        private = {"main.Ticket.attachment", "tournaments.Contest.proof"}
        fields = set()
        for model in apps.get_models():
            for field in model._meta.fields:
                if not isinstance(field, FileField):
                    continue
                name = f"{model._meta.label}.{field.name}"
                alias = "r2_private" if name in private else "r2_media"
                if field.storage.bucket_name != storages[alias].bucket_name:
                    raise CommandError(f"Incorrect storage for {name}")
                fields.add(name)
        if not private.issubset(fields) or not storages["r2_private"].querystring_auth:
            raise CommandError("Private storage configuration incomplete.")
        for alias in ("r2_media", "r2_private"):
            storage = storages[alias]
            data = uuid4().hex.encode()
            key = storage.save(f"deployment-probes/{uuid4().hex}.txt", ContentFile(data))
            try:
                with storage.open(key, "rb") as remote:
                    if remote.read() != data:
                        raise CommandError(f"Storage read mismatch for {alias}")
            finally:
                storage.delete(key)
            if storage.exists(key):
                raise CommandError(f"Storage cleanup failed for {alias}")
        self.stdout.write(f"Verified {len(fields)} upload fields and both R2 stores.")
