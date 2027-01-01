"""What changed in a section since this account last read it."""

import json
from dataclasses import asdict
from typing import Optional

from django.http import JsonResponse
from scitex_sdk.file_versions import file_version

from ..._utils._changes import trace
from ..._utils._history import Broken, History, remember
from ..._utils._workspace_files import UNREADABLE, AccessError
from .._editing_now import account_of, name_of
from .._host_boundary import standalone


def handle_history(request, project):
    """GET the steps of a section and what is new in it.

    ``pieces`` is the text now with what came and went ``since`` that version,
    or since this account last read. A ``step`` in it is an index of ``steps``.

    POST ``{path, version}``: this account has read it up to there. Opening a
    section marks nothing: only the person knows what they have read.

    For who may write: the steps hold words that are no longer in the paper.
    """
    if not (standalone() or request.writer_project_access.can_write is True):
        return JsonResponse({"error": "Access denied"}, status=403)
    if request.method == "POST":
        try:
            asked = json.loads(request.body)
        except ValueError:
            asked = None
        if not isinstance(asked, dict):
            return JsonResponse({"error": "Invalid JSON"}, status=400)
    else:
        asked = request.GET
    path = str(asked.get("path", ""))
    if not path.endswith(".tex"):
        return JsonResponse({"error": "Not found"}, status=404)
    files, account = project.files, account_of(request)
    try:
        now = files.read_bytes(path, inside=files.workspace)
        history = History(files, path)
        if request.method == "POST":
            history.mark_read(account, str(asked.get("version", "")))
        else:
            # A change that did not come through here is a step from now on.
            remember(files, path, ())(now, now)
        said = _said(request, history, account)
        said["pieces"] = _pieces(history, asked.get("since") or said["read"])
        return JsonResponse(said)
    except AccessError:
        return JsonResponse({"error": "Access denied"}, status=403)
    except (FileNotFoundError, LookupError):
        return JsonResponse({"error": "Not found"}, status=404)
    except Broken as error:
        return JsonResponse({"error": str(error), "code": "broken"}, status=409)


def last_change(request, project, section: dict) -> Optional[dict]:
    """``{at, by}`` of the text as it is now; None when nobody knows who wrote it."""
    files, path = project.files, section["path"]
    try:
        steps = History(files, path).steps()
        if not steps or not steps[-1].by:
            return None
        if steps[-1].version != file_version(files.read_bytes(path, files.workspace)):
            return None
    except (*UNREADABLE, ValueError):
        return None
    return {"at": steps[-1].at, "by": _hands(request, steps[-1])}


def _hands(request, step) -> list[dict]:
    account = account_of(request)
    return [
        {"name": name_of(request, who), "me": who == account, "agent": agent}
        for who, agent in step.by
    ]


def _pieces(history: History, since: Optional[str]) -> list[dict]:
    """Nothing for who never read it: all would be new."""
    if since is None:
        return []
    versions = [step.version for step in history.steps()]
    # The same text may have been there twice; the later time counts.
    start = len(versions) - 1 - versions[::-1].index(since) if since in versions else -1
    if start < 0:
        raise LookupError(since)
    base, *texts = (
        history.text(version).decode("utf-8", "replace") for version in versions[start:]
    )
    return [
        {**asdict(piece), "step": None if piece.step is None else start + piece.step}
        for piece in trace(base, texts)
    ]


def _said(request, history: History, account: str) -> dict:
    steps = history.steps()
    names = {
        who: name_of(request, who) for step in steps for who, _agent in step.by
    }
    return {
        "read": history.read_until(account),
        "steps": [
            {
                "at": step.at,
                "version": step.version,
                "by": [
                    {"name": names[who], "me": who == account, "agent": agent}
                    for who, agent in step.by
                ],
            }
            for step in steps
        ],
    }
