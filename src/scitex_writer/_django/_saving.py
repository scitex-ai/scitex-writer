"""The version a save is based on, and the answers to a save that is refused."""

from __future__ import annotations

from django.http import JsonResponse
from django.utils.translation import get_language
from scitex_logging import getLogger
from scitex_sdk.file_versions import (
    NO_FILE,
    FileBusy,
    FileChanged,
    file_busy_body,
    file_changed_body,
)

from .._utils._in_use import InUse
from .._utils._manuscript_lock import RuntimeClosed
from .._utils._paper_languages import OriginalIsKept
from ._editing_now import in_use_body

logger = getLogger(__name__)
_said_without_version = False


class InvalidVersion(ValueError):
    """The version that was sent is no version."""


def sent_version(data: dict) -> str:
    """The version the sent text is based on; ``"none"`` when none was sent.

    Pages opened before the update and some programs send none. Such a save can
    make a new file, but never replaces one it has not read. It is logged once
    per process.
    """
    version = data.get("version")
    if version is None:
        global _said_without_version
        if not _said_without_version:
            _said_without_version = True
            logger.warning(
                "[Writer] A file is saved without the version it is based on "
                "(an old page or another program); it can only make a new file"
            )
        return NO_FILE
    if not isinstance(version, str) or not version:
        raise InvalidVersion("version must be the one the file was read with")
    return version


def refused_save(
    refusal: FileChanged | FileBusy | InUse | OriginalIsKept | RuntimeClosed, request
) -> JsonResponse:
    """409 ``file_changed``, 423 ``file_in_use``, 503 ``file_busy``, or 403."""
    if isinstance(refusal, RuntimeClosed):
        said = (
            "保存していません。このアカウントは、論文の「runtime」フォルダに"
            "書き込めません。論文の持ち主に書き込みの許可を頼み、"
            "もう一度保存してください。"
            if (get_language() or "").startswith("ja")
            else str(refusal)
        )
        body = {"success": False, "code": "runtime_closed", "error": said}
        return JsonResponse(body, status=403)
    if isinstance(refusal, OriginalIsKept):
        said = (
            "この論文の SSOT（原本）は、人は編集できません。"
            "英語や日本語など、各言語の文章に書いてください。保存していません。"
            if (get_language() or "").startswith("ja")
            else "Nobody edits the SSOT (the original) of this paper by hand. "
            "Write in one of the languages. Nothing was saved."
        )
        body = {"success": False, "code": "original_is_kept", "error": said}
        return JsonResponse(body | {"write_in": refusal.write_in}, status=403)
    if isinstance(refusal, InUse):
        return JsonResponse(in_use_body(refusal, request), status=refusal.status)
    if isinstance(refusal, FileBusy):
        return JsonResponse(file_busy_body(refusal), status=refusal.status)
    body = file_changed_body(refusal)
    if refusal.expected == NO_FILE and refusal.current != NO_FILE:
        body["error"] += (
            "ファイルを読み直し、そのバージョンを付けて保存してください。"
            if (get_language() or "").startswith("ja")
            else " Read the file again and send the version it has."
        )
    return JsonResponse(body, status=refusal.status)
