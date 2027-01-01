"""How an agent reaches a shared text: over the same address, with the same rights, as a page.

It says the site's own address as the place it comes from, as a page of the site
does, and shows a key instead of a sign-in.
"""

from __future__ import annotations

import asyncio
from typing import Awaitable, Callable, Optional, TypeVar
from urllib.parse import urlsplit

try:
    from autobahn.asyncio.websocket import (
        WebSocketClientFactory,
        WebSocketClientProtocol,
    )
except ImportError as error:
    raise ImportError(
        "Writing together needs autobahn: pip install 'scitex-writer[all]'"
    ) from error

from .._utils._site import NotAsked, api_address
from . import WIRE_REVISION
from ._hand import Hand, NotWritten

T = TypeVar("T")
OPENED_WITHIN_S = 20.0


def visit(
    page: str, path: str, key: Optional[str], work: Callable[[Hand], Awaitable[T]]
) -> T:
    """What ``work`` gives in the section ``path`` of the paper at the address ``page``."""
    return asyncio.run(_visit(line_of(page, path, bool(key)), key, work))


def line_of(page: str, path: str, with_key: bool = False) -> str:
    """The address of the line, from the one a browser shows for the paper."""
    try:
        address = api_address(
            page, "together", with_key, path=path, writer_wire=WIRE_REVISION
        )
    except NotAsked as refusal:
        raise NotWritten(str(refusal)) from None
    return "ws" + address.removeprefix("http")


async def _visit(address: str, key: Optional[str], work):
    where = urlsplit(address)
    secure = where.scheme == "wss"
    opened = asyncio.get_running_loop().create_future()

    class Line(WebSocketClientProtocol):
        hand: Hand

        def onOpen(self):
            self.hand = Hand(lambda said: self.sendMessage(said, True))
            opened.done() or opened.set_result(self)

        def onMessage(self, payload, isBinary):
            if isBinary:
                self.hand.hear(payload)

        def onClose(self, wasClean, code, reason):
            if opened.done():
                opened.cancelled() or self.hand.over(code)
            else:
                opened.set_exception(NotWritten("the site does not open a line here"))

    factory = WebSocketClientFactory(
        address,
        origin=f"{'https' if secure else 'http'}://{where.netloc}",
        headers={"Authorization": f"Bearer {key}"} if key else {},
    )
    factory.protocol = Line
    port = where.port or (443 if secure else 80)
    connect = asyncio.get_running_loop().create_connection
    try:
        await connect(factory, where.hostname, port, ssl=secure or None)
        line = await asyncio.wait_for(opened, OPENED_WITHIN_S)
    except (OSError, asyncio.TimeoutError):
        raise NotWritten("the site cannot be reached") from None
    try:
        return await work(line.hand)
    finally:
        line.sendClose(1000)


# EOF
