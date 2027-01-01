"""One more writer in a shared text: an agent, or any program with a key.

It is what a page is to a person: it joins the text, has a cursor of its own,
types, and knows when its letters are in the file. How the messages travel is not
its business (``_ai.py``).
"""

from __future__ import annotations

import asyncio
import json
from typing import Callable, Optional

from ._crdt import (
    Awareness,
    Decoder,
    Doc,
    Text,
    YMessageType,
    YSyncMessageType,
    create_awareness_message,
    create_sync_message,
    create_update_message,
    handle_sync_message,
)
from ._door import BROKEN, FULL, HOST_AWAY, LINE_ENDS, NOT_ALLOWED, RIGHTS, TOO_MUCH
from ._merge import edits
from ._room import LAST, PART, ROOM, SAVED

LETTER_EVERY_S = 0.06
#: A long text comes in larger pieces: nobody waits minutes to see it typed.
PIECES_AT_MOST = 150
SAVED_WITHIN_S = 30.0

_REASONS = {
    NOT_ALLOWED: "this account may not open the section, or there is no such section",
    TOO_MUCH: "the text is too long",
    FULL: "too many write in this section now",
    HOST_AWAY: "the site cannot answer now; try again",
    LINE_ENDS: "the section has other line ends (CR) and cannot be shared; save it once",
    BROKEN: "the server did not understand this version of scitex-writer",
}


#: How far the other end is: the first message of the two that make texts equal.
_STATE = bytes([YMessageType.SYNC, YSyncMessageType.SYNC_STEP1])


class NotWritten(Exception):
    """Why nothing was written, or why it is not known to be saved."""


class Hand:
    """``tell`` sends one message. ``hear`` and ``over`` are called from outside."""

    def __init__(self, tell: Callable[[bytes], None]):
        self._tell = tell
        self._doc = Doc()
        self._text = self._doc.get("text", type=Text)
        self._people = Awareness(self._doc)
        self._may_write: Optional[bool] = None
        self._write_revocations = 0
        self._here = False
        self._said: dict = {}
        self._begun = b""
        #: The number of the room; and a question about what is saved: "", then
        #: "asked", "answering" and "answered".
        self._room, self._question = b"", ""
        self._ended = ""
        self._news = asyncio.Event()
        #: Where it types, in letters.
        self._at = 0

    # -- from the line ---------------------------------------------------------

    def hear(self, message: bytes) -> None:
        kind, body = message[0], message[1:]
        if kind == PART:
            self._begun += body[1:]
            if body[0] == LAST:
                whole, self._begun = self._begun, b""
                self.hear(whole)
            return
        if kind == ROOM:
            self._room = message
            self._tell(message)  # it has no text of its own: it may join any room
            self._tell(create_sync_message(self._doc))
        elif message[:2] == _STATE and self._question == "asked":
            self._question = (
                "answering"  # all of this hand went out before the question
            )
        elif kind == YMessageType.SYNC:
            before = str(self._text)
            answer = handle_sync_message(body, self._doc)
            self._follow(before)
            if answer is not None:
                self._tell(answer)
            self._here = self._here or body[0] == YSyncMessageType.SYNC_STEP2
        elif kind == RIGHTS:
            may_write = json.loads(body)["write"]
            if self._may_write and not may_write:
                self._write_revocations += 1
            self._may_write = may_write
        elif kind == SAVED:
            self._said = json.loads(body)
            if self._question == "answering":
                self._question = "answered"
        self._news.set()

    def over(self, code: Optional[int]) -> None:
        self._ended = _REASONS.get(code, "the connection ended")
        self._news.set()

    # -- what an agent does ----------------------------------------------------

    async def read(self) -> str:
        """The text as all who write have it now."""
        await self._until(lambda: self._here)
        return str(self._text)

    async def find(self, after: str = "", instead_of: str = "") -> int:
        """Where words would come. Both must be in the text exactly once:
        nothing is written at a place that was only guessed."""
        await self._until(lambda: self._here and self._may_write is not None)
        if not self._may_write:
            raise NotWritten("this account may read the section, and not write it")
        text = str(self._text)
        if not (after or instead_of):
            return len(text)
        return _place(text, after or instead_of) + len(after)

    async def write(
        self, words: str, after: str = "", instead_of: str = "", pause=LETTER_EVERY_S
    ) -> None:
        """Type ``words`` behind ``after``, in place of ``instead_of``, or at the end."""
        start = await self.find(after, instead_of)
        write_revocations = self._write_revocations
        if instead_of and not after:
            self._change(start, instead_of, "")
        self._at = start
        size = max(1, -(-len(words) // PIECES_AT_MOST))
        for n in range(0, len(words), size):
            piece = words[n : n + size]
            self._change(self._at, "", piece)
            self._at += len(piece)
            self._show()
            await asyncio.sleep(pause)
        await self._saved(bool(instead_of), write_revocations)

    def _change(self, at: int, old: str, new: str) -> None:
        if self._ended:
            raise NotWritten(self._ended)
        had = self._doc.get_state()
        begin = len(str(self._text)[:at].encode())  # pycrdt counts bytes
        with self._doc.transaction():
            if old:
                del self._text[begin : begin + len(old.encode())]
            if new:
                self._text.insert(begin, new)
        self._tell(create_update_message(self._doc.get_update(had)))

    def _follow(self, before: str) -> None:
        """Others wrote: the own place moves with the letter before it.

        Not by pycrdt's sticky index: behind letters of several bytes, as
        Japanese has, that names another letter or none.
        """
        for i, j, text in edits(before, str(self._text)):
            if j <= self._at and i < self._at:
                self._at += len(text) - (j - i)
            elif i < self._at:
                self._at = i

    def _show(self) -> None:
        """The cursor stands behind the last letter typed here."""
        own = self._doc.client_id
        last = {"client": own, "clock": _clocks(self._doc.get_state())[own] - 1}
        behind = {"item": last, "assoc": -1}
        # The site puts the name of the account in the place of this one.
        user = {"name": "AI", "color": "#5b4bb0"}
        self._people.set_local_state(
            {"user": user, "selection": {"anchor": behind, "head": behind}}
        )
        me = self._people.encode_awareness_update([self._people.client_id])
        self._tell(create_awareness_message(me))

    async def _saved(self, removed: bool, write_revocations: int) -> None:
        own = self._doc.client_id
        letters = _clocks(self._doc.get_state()).get(own, 0)

        def is_in() -> bool:
            # A refused deletion does not advance the room's clock, so a save
            # reply can match even after the door has withdrawn write access.
            if removed and self._write_revocations != write_revocations:
                raise NotWritten(
                    "write access was withdrawn before the site confirmed the save"
                )
            said = self._said
            if not said.get("saved"):
                return False
            if _clocks(bytes.fromhex(said["has"])).get(own, 0) < letters:
                return False
            return not removed or (self._question == "answered" and not said["open"])

        if removed:
            # A removal has no number. The line keeps the order: what the site says
            # of the file behind this question, it says with the removal in its text.
            self._question = "asked"
            self._tell(self._room)
        try:
            await asyncio.wait_for(self._until(is_in), SAVED_WITHIN_S)
        except asyncio.TimeoutError:
            raise NotWritten("the site did not say that the text is saved") from None

    async def _until(self, true: Callable[[], bool]) -> None:
        while not true():
            if self._ended:
                raise NotWritten(self._ended)
            self._news.clear()
            await self._news.wait()


def _place(text: str, words: str) -> int:
    count = text.count(words)
    if count != 1:
        how = "is not in the section" if not count else f"is there {count} times"
        raise NotWritten(f"{words!r} {how}: name words that are there once")
    return text.index(words)


def _clocks(state: bytes) -> dict[int, int]:
    """How many letters of each writer a state has."""
    decoder = Decoder(state)
    count = decoder.read_var_uint()
    return {decoder.read_var_uint(): decoder.read_var_uint() for _ in range(count)}


# EOF
