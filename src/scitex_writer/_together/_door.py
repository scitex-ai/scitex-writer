"""The door of a room: who comes in, who may write there, and how much.

A live connection stays open for hours, so the answer it got at the beginning is
not enough. The host is asked again when the last answer is older than
``ASK_AGAIN_S``: before anything is merged (:meth:`Door.hear`), and for those who
only read (:meth:`Door.look`, called again and again). No answer means no.
"""

from __future__ import annotations

import json
from typing import Awaitable, Callable, Optional

import scitex_logging as slogging

from ._crdt import (
    Decoder,
    YMessageType,
    YSyncMessageType,
    create_awareness_message,
    read_message,
    write_message,
    write_var_uint,
)
from ._rights import Rights
from ._room import ROOM, Room

log = slogging.getLogger(__name__)

#: So old an answer of the host may be. With ``LOOK_EVERY_S`` and the time the host
#: has to answer, a right that was taken away counts no more after 15 seconds.
ASK_AGAIN_S = 4.0
LOOK_EVERY_S = 1.0
#: Below the 1 MiB of daphne, which would close the line without our reason.
MESSAGE_BYTES = 1_000_000
TEXT_BYTES = 5_000_000
IN_ONE_ROOM = 20
#: So many messages at once, and then so many in a second. A letter is two.
AT_ONCE, IN_A_SECOND = 400, 100
CURSOR_BYTES = 4_000
#: How often one connection may ask for the whole text. A page asks once.
WHOLE_TEXTS = 3

#: Our own message: name and right of the page that hears it, as JSON.
RIGHTS = 101

#: Why a connection was closed. The page keeps its text in every case.
BROKEN, NOT_ALLOWED, TOO_MUCH, FULL, HOST_AWAY = 4400, 4403, 4413, 4429, 4503
#: The file has other line ends than the pages count with. The next save of a page
#: makes them equal, and the page tries again by itself.
LINE_ENDS = 4415

#: Behind the names, in white: each has a contrast of 4.5 or more.
COLORS = (
    "#b3541e", "#1f7a4d", "#5b4bb0", "#1f5fa8",
    "#a02c5a", "#0e7079", "#7a5200", "#4a5568",
)  # fmt: skip


class Broken(ValueError):
    """This is no message of a page of ours."""


class TooMuch(ValueError):
    """More than a page of ours ever asks for."""


class Door:
    """One connection. ``ask`` is the host's answer now, never one from before."""

    def __init__(
        self,
        room: Room,
        tell: Callable[[bytes], None],
        close: Callable[[int], Awaitable[None]],
        ask: Callable[[], Awaitable[Optional[Rights]]],
        clock: Callable[[], float],
    ):
        self.room, self.tell = room, tell
        self._close, self._ask, self._clock = close, ask, clock
        self.rights: Optional[Rights] = None
        self._asked_at = self._counted_at = clock()
        self._left = float(AT_ONCE)
        self._whole_texts = 0
        self._cursor: Optional[int] = None
        self._color = ""
        self._inside = False

    @property
    def who(self) -> tuple[str, bool]:
        return (self.rights.account, self.rights.is_agent) if self.rights else ("", False)

    async def come(self) -> None:
        if not await self._ask_now():
            return
        if self.room.closed:  # while the host was asked; the next try opens another
            return await self.leave(HOST_AWAY)
        if len(self.room.writers) >= IN_ONE_ROOM:
            return await self.leave(FULL)
        self._inside = True
        self._say_rights()
        self.room.enter(self)

    async def leave(self, code: Optional[int] = None) -> None:
        if self._inside:
            self._inside = False
            self.room.leave(self)
        if code is not None:
            await self._close(code)

    async def look(self) -> None:
        """For the one who only reads: is the right still there?"""
        if self._inside and self._clock() - self._asked_at >= ASK_AGAIN_S:
            await self._ask_now()

    async def hear(self, message: bytes) -> None:
        if not self._inside or not message:
            return
        if len(message) > MESSAGE_BYTES or not self._count():
            return await self.leave(TOO_MUCH)
        await self.look()
        if not self._inside:
            return
        try:
            allowed = self._allowed(message)
            if allowed is None:
                return
            if self.room.size + len(allowed) > TEXT_BYTES and _changes(allowed):
                return await self.leave(TOO_MUCH)
            self.room.hear(self, allowed)
        except TooMuch:
            await self.leave(TOO_MUCH)
        except Exception as error:  # whatever a stranger can make the parser raise
            log.info("a message was refused: %s", type(error).__name__)
            await self.leave(BROKEN)

    # -- what may pass ---------------------------------------------------------

    def _allowed(self, message: bytes) -> Optional[bytes]:
        """The message as it may go on: as it is, changed, or not at all."""
        kind = message[0]
        if kind == ROOM:
            return message
        if kind == YMessageType.AWARENESS:
            return self._own_cursor(read_message(message[1:]))
        if kind != YMessageType.SYNC:
            raise Broken
        if _changes(message):
            return message if self.rights.may_write else None
        self._whole_texts += 1
        if self._whole_texts > WHOLE_TEXTS:
            raise TooMuch
        return message

    def _own_cursor(self, update: bytes) -> Optional[bytes]:
        """Only the own cursor, with the name of the account and a place, no more.

        A cursor of another connection is passed over, and nobody is sent away for
        it: a page whose line broke is often back before its old line is gone.
        """
        if len(update) > CURSOR_BYTES:
            raise Broken
        said = Decoder(update)
        if said.read_var_uint() != 1:
            raise Broken
        number, count = said.read_var_uint(), said.read_var_uint()
        state = json.loads(said.read_var_string())
        if self._cursor is None and number not in self.room.people.states:
            self._cursor = number
        if number != self._cursor:
            return None
        if state is None:
            self._cursor = None  # the page begins anew, with a new number
        else:
            place = place_of(state.get("selection"))
            state = {"user": self._shown(), "selection": place}
        text = json.dumps(state).encode()
        head = b"".join(write_var_uint(n) for n in (1, number, count))
        return create_awareness_message(head + write_message(text))

    def _shown(self) -> dict:
        name = self.rights.name
        self._color = self._color or self._free_color(sum(map(ord, name)))
        return {"name": name, "color": self._color, "agent": self.rights.is_agent}

    def _free_color(self, begin: int) -> str:
        """The same one for a name as a rule, but none that somebody here has."""
        turned = [COLORS[(begin + n) % len(COLORS)] for n in range(len(COLORS))]
        states = self.room.people.states.values()
        taken = {(state.get("user") or {}).get("color") for state in states}
        return next((color for color in turned if color not in taken), turned[0])

    def _count(self) -> bool:
        now = self._clock()
        gained = (now - self._counted_at) * IN_A_SECOND
        self._left = min(AT_ONCE, self._left + gained) - 1
        self._counted_at = now
        return self._left >= 0

    # -- the host --------------------------------------------------------------

    async def _ask_now(self) -> bool:
        before = self.rights
        try:
            self.rights = await self._ask()
        except Exception as error:
            log.warning("the host gave no answer on rights: %s", type(error).__name__)
            self.rights = None
            await self.leave(HOST_AWAY)
            return False
        self._asked_at = self._clock()
        if self.rights is None:
            await self.leave(NOT_ALLOWED)
            return False
        if self._inside and self.rights != before:
            self._say_rights()
        return True

    def _say_rights(self) -> None:
        said = {"name": self.rights.name, "write": self.rights.may_write}
        self.tell(bytes([RIGHTS]) + json.dumps(said).encode())


def place_of(selection) -> Optional[dict]:
    """A cursor in exactly the form the pages draw, or none.

    Anything else would stop the drawing in the page of everybody else.
    """
    if not isinstance(selection, dict):
        return None
    ends = {end: _end_of(selection.get(end)) for end in ("anchor", "head")}
    return ends if all(ends.values()) else None


def _end_of(place) -> Optional[dict]:
    if not isinstance(place, dict) or place.get("type") is not None:
        return None
    item, side = place.get("item"), place.get("assoc", 0)
    if not _is_number(side, -1) or place.get("tname", "text") not in ("text", None):
        return None
    if item is not None:
        if not isinstance(item, dict):
            return None
        item = {name: item.get(name) for name in ("client", "clock")}
        if not all(_is_number(number, 0) for number in item.values()):
            return None
    elif place.get("tname") != "text":
        return None
    return {"type": None, "tname": "text", "item": item, "assoc": side}


def _is_number(value, least: int) -> bool:
    return type(value) is int and least <= value < 2**53


def _changes(message: bytes) -> bool:
    """Whether this message can change the text; a question for it cannot."""
    is_sync = message[0] == YMessageType.SYNC
    return is_sync and message[1] != YSyncMessageType.SYNC_STEP1
