"""The version a save is based on, and the answers to a save that is refused."""

from __future__ import annotations

from django.http import JsonResponse
from scitex_logging import getLogger
from scitex_sdk.file_versions import (
    FileBusy,
    FileChanged,
    file_busy_body,
    file_changed_body,
)

logger = getLogger(__name__)
_said_without_version = False


class InvalidVersion(ValueError):
    """The version that was sent is no version."""


def sent_version(data: dict) -> str | None:
    """The version the sent text is based on; ``None`` when none was sent.

    Pages opened before the update and other programs send none. Such a save
    still replaces the file, and is logged once per process.
    """
    version = data.get("version")
    if version is None:
        global _said_without_version
        if not _said_without_version:
            _said_without_version = True
            logger.warning(
                "[Writer] A file is saved without the version it is based on "
                "(an old page or another program); it replaces what is there"
            )
        return None
    if not isinstance(version, str) or not version:
        raise InvalidVersion("version must be the one the file was read with")
    return version


def refused_save(refusal: FileChanged | FileBusy) -> JsonResponse:
    """409 with ``file_changed`` or 503 with ``file_busy``."""
    body = file_changed_body if isinstance(refusal, FileChanged) else file_busy_body
    return JsonResponse(body(refusal), status=refusal.status)
