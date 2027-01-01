"""Who is editing a file, between the page and :mod:`scitex_writer._utils._in_use`.

A page sends its sign to the address it saves at (``POST api/file``), with
``hold`` and without a text:

* ``"go on"``: somebody types here. Begins or keeps the own hold.
* ``"look"``: only asks.
* ``"take over"``: takes the file from somebody else. For persons only.
* ``"end"``: nobody types here any more.

``holder`` is a word the page makes up for itself. The file is named by
``hold_on``, not by ``path``: a server from before the holds then finds no file
to save and refuses the request. With a ``path`` it would save an empty text.
"""

from __future__ import annotations

from typing import Optional

from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.db import DatabaseError
from django.http import JsonResponse
from django.utils.crypto import salted_hmac
from django.utils.translation import get_language
from scitex_sdk.file_versions import NO_FILE, file_version

from .._utils import _in_use
from ._host_boundary import standalone
from ._page_build import name_of_build

_SIGNS = ("go on", "look", "take over", "end")
_WORD_LENGTHS = range(16, 201)


def sent_holder(data: dict) -> Optional[str]:
    """The word of the page that saves; None for a program that sends none."""
    from ._saving import InvalidVersion

    holder = data.get("holder")
    if holder is None:
        return None
    if not isinstance(holder, str) or len(holder) not in _WORD_LENGTHS:
        raise InvalidVersion("holder must be a word of 16 to 200 characters")
    return holder


def begin_hold(request, files, name: str, version: str, holder) -> None:
    """The save of a page is a sign too. ``InUse`` when somebody else is there.

    A program that sends no word gets no hold: its next save, or that of
    another program, would have to wait for it. Neither does a new file.
    """
    if holder is None or version == NO_FILE:
        return
    place = files.place_of_hold(name)
    if place is not None:
        _take(request, place, holder)


def handle_hold(request, files, data: dict) -> JsonResponse:
    """Answer the sign of a page: the hold now, the version of the file, and the build of the page."""
    sign, holder, name = data["hold"], sent_holder(data), data.get("hold_on")
    named = isinstance(name, str) and name != ""
    if sign not in _SIGNS or holder is None or not named:
        return JsonResponse({"error": "This is no sign of a page"}, status=400)
    if sign == "take over" and is_program(request):
        body = {"success": False, "code": "only_a_person_takes_over"}
        body["error"] = "Only a person can take over. Wait until the file is free."
        return JsonResponse(body, status=403)
    files.place(name, files.workspace)  # AccessError: not a file of the project
    try:
        version = file_version(files.read_bytes(name, files.workspace))
    except FileNotFoundError:
        return JsonResponse({"error": "File not found"}, status=404)
    place = files.place_of_hold(name)
    if sign == "end":
        _in_use.release(*place, holder)
    elif sign != "look":
        try:
            _take(request, place, holder, over=sign == "take over")
        except _in_use.InUse:
            pass  # said below
    hold = describe(_in_use.look(*place), request, holder)
    answer = {"success": True, "hold": hold, "version": version}
    return JsonResponse({**answer, "build": name_of_build()})


def describe(hold: Optional[_in_use.Hold], request, holder=None) -> Optional[dict]:
    """What the page or program may know about ``hold``."""
    if hold is None or not (_in_use.holding() or hold.is_of(holder)):
        return None
    who = hold.sealed_who(_seal)
    yourself = bool(who) and who == account_of(request)
    return {
        "mine": hold.is_of(holder),
        "yourself": yourself,
        "kind": hold.kind,
        "name": _name(request, who),
        "since": hold.since,
        "until": hold.until,
    }


def in_use_body(refusal: _in_use.InUse, request) -> dict:
    """The body of the 423 answer. The text stays with the one who sent it."""
    hold = describe(refusal.hold, request)
    if (get_language() or "").startswith("ja"):
        who = f"{hold['name']}さんが" if hold["name"] else "ほかの人が"
        error = f"{who}このファイルを編集中です。今回の内容は保存していません。"
    else:
        who = hold["name"] or "Somebody else"
        error = f"{who} is editing this file. Your version was not saved."
    return {
        "success": False,
        "code": refusal.code,
        "error": error,
        "path": refusal.path,
        "in_use": hold,
    }


def _take(request, place, holder: str, over: bool = False) -> None:
    kind = "ai" if is_program(request) else "person"
    who = account_of(request)
    if not _in_use.holding():
        # Only a sign that somebody is here. A program leaves that of a person.
        now = _in_use.look(*place)
        if kind == "ai" and now and now.kind == "person" and not now.is_of(holder):
            return
        over = True
    _in_use.take(*place, holder, kind=kind, who=who, seal=_seal, over=over)


def _seal(text: str) -> str:
    return salted_hmac("scitex_writer.in-use", text, algorithm="sha256").hexdigest()


def is_program(request) -> bool:
    """A browser signs in with its session, a program with a key of its own."""
    authorization = request.headers.get("Authorization", "")
    by_key = authorization.lower().startswith("bearer ")
    return by_key or "X-SciTeX-Onsite" in request.headers


def account_of(request) -> str:
    if standalone():
        return "local"
    key = getattr(getattr(request, "user", None), "pk", None)
    return "" if key is None else str(key)


def name_of_sender(request) -> str:
    """The name beside a comment: the shown name and the user name.

    Anybody can write any full name; the user name belongs to one account.
    """
    return name_of(request, account_of(request))


def name_of(request, who: str) -> str:
    """The same for the account ``who``; empty when nobody can say."""
    account = _account(request, who)
    name = _shown(account)
    username = account.get_username() if name else ""
    if username in ("", name) or "@" in username:
        return name
    return f"{name} ({username})"


def _name(request, who: str) -> str:
    return _shown(_account(request, who))


def _account(request, who: str):
    if not who or standalone():
        return None
    # The host's own accounts, whatever model it uses.
    accounts = getattr(request.user.__class__, "_default_manager", None)
    if accounts is None:
        return None
    try:
        return accounts.get(pk=who)
    except (ObjectDoesNotExist, ValidationError, ValueError, DatabaseError):
        return None


def _shown(account) -> str:
    """The shown name, never a mail address."""
    if account is None:
        return ""
    for name in (account.get_full_name(), account.get_username()):
        if name and "@" not in name:
            return name
    return ""
