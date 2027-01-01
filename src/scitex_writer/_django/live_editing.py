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


def is_on() -> bool:
    """Whether this process answers live connections; the page is told."""
    return _on


def with_live_editing(application, ask=None):
    """``application`` and, at the Writer address for it, the shared text.

    ``ask`` is the whole application of the site, when ``application`` is only a
    part of it. Who may come in is asked of it by an ordinary request of the
    same person, again and again.
    """
    from .._together._door import BROKEN
    from .._together._host import ask as ask_host
    from .._together._socket import Rooms, serve

    global _on
    _on = True
    together = serve(partial(ask_host, ask or application), Rooms())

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
