"""Several people, and their agents, in one section at the same time.

A site that wants it puts this around the part of its ASGI application that
handles live connections, INSIDE its check of the page they come from::

    "websocket": AllowedHostsOriginValidator(
        with_live_editing(own_live_connections, ask=whole_application)
    )

Only then do the pages open live connections; without it they save as before.
Needs ``pycrdt`` and a server that keeps connections open, in ONE process: a
room lies in the memory of the process that has it.
"""

from __future__ import annotations

from functools import partial
from urllib.parse import parse_qs

from .._together import WIRE_REVISION

ENDPOINT = "api/together"
_on = False
_rooms = None


def is_on() -> bool:
    """Whether this process answers live connections; the page is told."""
    return _on


class NoRoomsHere(RuntimeError):
    """This process does not serve the shared texts, so it cannot say that all are saved."""

    def __init__(self):
        super().__init__(
            "This process does not serve the shared texts. Call it in the server process "
            "that does, and in each of them if there are several."
        )


async def save_and_close_rooms(within: float = 20.0) -> list:
    """For the site, before it stops this process: save every shared text, name the unsaved.

    An empty list: all is in the files, and the process may stop. Else one
    ``(file, kept)`` for each text that is not. ``kept``: no letter is lost, they are
    beside the file and the next process puts them in; without it they are only in
    this process and in the open pages. Then ask again before stopping.

    From the call on nobody comes in; ``open_rooms_again`` when the stop is called off.
    It must run in the process that has the rooms, and speaks for that one alone; in
    another one it raises ``NoRoomsHere``. Who may call it is for the site to
    check, and the paths are for the site alone, never for a browser.
    """
    if _rooms is None:
        raise NoRoomsHere
    return await _rooms.save_and_close(within)


def open_rooms_again() -> None:
    """The process does not stop after all. To be called where the rooms run."""
    if _rooms is not None:
        _rooms.open_again()


def with_live_editing(application, ask=None):
    """``application`` and, at the Writer address for it, the shared text.

    ``ask`` is the whole application of the site, when ``application`` is only a
    part of it. Who may come in is asked of it by an ordinary request of the
    same person, again and again.
    """
    from .._together._door import BROKEN
    from .._together._host import ask as ask_host
    from .._together._socket import Rooms, serve

    global _on, _rooms
    # One for the process: the rooms of an earlier call are not to be forgotten.
    _on, _rooms = True, _rooms or Rooms()
    together = serve(partial(ask_host, ask or application), _rooms)

    async def both(scope, receive, send):
        live = scope["type"] == "websocket" and scope["path"].endswith("/" + ENDPOINT)
        if not live:
            return await application(scope, receive, send)
        query = scope.get("query_string", b"").decode("ascii", errors="replace")
        wire = parse_qs(query, keep_blank_values=True).get("writer_wire")
        if wire == [WIRE_REVISION]:
            return await together(scope, receive, send)
        if (await receive())["type"] == "websocket.connect":
            # Older pages recognize this terminal close and go back to the
            # ordinary, version-checked save path. They must receive no room data.
            await send({"type": "websocket.accept"})
            await send({"type": "websocket.close", "code": BROKEN})

    return both
