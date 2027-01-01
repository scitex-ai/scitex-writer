"""The host's answer for a live connection: who is this, and may they be here?

A live connection passes none of the host's middleware. So the host is asked by
the way it answers every page: a request to the same address, with the headers
the connection came with, through the whole application. Whatever the host
decides there (signed in, project, right, closed for repairs) holds here too,
and holds again at each question.
"""

from __future__ import annotations

import asyncio
from typing import NamedTuple, Optional

from ._rights import Rights
from ._store import Store

#: Where the view puts its answer. It goes through the memory of this process
#: only: the place of a file is never told to a browser.
ANSWER = "scitex_writer.together"
_OF_THE_CONNECTION = (b"connection", b"upgrade", b"content-length", b"content-type")


class Place(NamedTuple):
    """The text this connection is about, and what the person may do there."""

    store: Store
    rights: Rights


class HostAway(RuntimeError):
    """The host gave no answer. That is no yes."""


async def ask(application, scope: dict) -> Optional[Place]:
    """The place for the connection ``scope`` now, or None when it has none."""
    headers = [
        (name, value)
        for name, value in scope["headers"]
        if name.lower() not in _OF_THE_CONNECTION
        and not name.lower().startswith(b"sec-websocket-")
    ]
    answer: dict = {}
    request = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "GET",
        "scheme": "https" if scope.get("scheme") == "wss" else "http",
        "path": scope["path"],
        "raw_path": scope.get("raw_path"),
        "query_string": scope["query_string"],
        "root_path": scope.get("root_path", ""),
        "headers": headers,
        "client": scope.get("client"),
        "server": scope.get("server"),
        ANSWER: answer,
    }
    status = 0
    asked = False

    async def receive():
        nonlocal asked
        if not asked:
            asked = True
            return {"type": "http.request", "body": b"", "more_body": False}
        # Django waits here for the end of the browser; it never comes.
        await asyncio.Event().wait()

    async def send(message):
        nonlocal status
        if message["type"] == "http.response.start":
            status = message["status"]

    await application(request, receive, send)
    if status == 200 and "place" in answer:
        return answer["place"]
    if status == 0 or status >= 500:
        raise HostAway(f"the host answered {status}")
    return None

