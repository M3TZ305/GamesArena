from urllib.parse import urlsplit

from django.conf import settings
from django.contrib.staticfiles.storage import StaticFilesStorage
from django.core.files.storage import default_storage, storages
from django.core.exceptions import ImproperlyConfigured
from django.utils.encoding import filepath_to_uri


class PublicStaticStorage(StaticFilesStorage):
    """Use the optional public origin only for publisher art and home media."""

    def url(self, name):
        base = settings.PUBLIC_ASSET_CDN
        if base and name.startswith(("games/art/", "main/media/", "images/")):
            origin = urlsplit(base)
            if origin.scheme != "https" or not origin.hostname or origin.username or origin.query or origin.fragment:
                raise ImproperlyConfigured("PUBLIC_ASSET_CDN must be an HTTPS directory URL.")
            return f"{base}/{filepath_to_uri(name)}"
        return super().url(name)


def match_evidence_storage():
    return storages["r2_private"] if settings.USE_R2_STORAGE else default_storage
