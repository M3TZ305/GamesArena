from django.conf import settings
from django.core.files.storage import default_storage, storages


def match_evidence_storage():
    if settings.USE_R2_STORAGE:
        return storages["r2_private"]

    return default_storage