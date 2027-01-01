"""One text that several write at the same time. The file on the disk stays the truth."""

from __future__ import annotations

import asyncio
import json
import re
import time
from contextlib import contextmanager
from typing import Any, Callable, Generator, Protocol
from uuid import uuid4

import scitex_logging as slogging

from ._crdt import (
    Awareness,
    Doc,
    Text,
    YMessageType,
    create_awareness_message,
    create_sync_message,
    create_update_message,
    handle_sync_message,
    read_message,
)
from ._merge import Plan, alike, in_bytes, plan, rebased
from ._store import Store, version_of

log = slogging.getLogger(__name__)

SAVE_AFTER_S = 0.5
#: While people type without a pause, a save comes after so long all the same.
LONGEST_S = 5.0
#: After a save that did not succeed.
AGAIN_AFTER_S = 5.0
LOOK_EVERY_S = 0.5
#: A file that is another one at each look is taken as it is after so long.
UNSTEADY_FOR_S = 5.0
#: Our own message, beside the two of the Yjs protocol: the number of the room.
ROOM = 100
#: And as JSON: whether the text could be saved, the version of the file, and
#: how far the letters of each page are in it (a Yjs state vector, in hex).
SAVED = 102
#: A piece of a message that is too long for the line: MORE or LAST, and the piece.
#: A page from before there were pieces takes the second number for a kind of sync
#: message. 0 to 2 are some: it would believe that it has the text now.
PART = 103
MORE, LAST = 11, 10

#: What touches a file, and may take long. Never the shared text: that is not for threads.
Step = Callable[[], Any]
Steps = Generator[Step, Any, Any]


def _taken_apart(kept: bytes) -> tuple[bytes, str, bytes]:
    """The number of the room, the text of the file, and the shared text."""
    rest, size = kept[20:], int.from_bytes(kept[16:20], "big")
    return kept[:16], rest[:size].decode(), rest[size:]


def evened(text: str) -> str:
    """With one letter for the end of a line, as the pages count."""
    return text.replace("\r\n", "\n").replace("\r", "\n")


def all_in_the_file(kept: bytes) -> bool:
    """Whether the file had every letter of this kept state."""
    _, on_disk, state = _taken_apart(kept)
    doc = Doc()
    text = doc.get("text", type=Text)
    doc.apply_update(state)
    return str(text) == on_disk


class Writer(Protocol):
    #: For the record: the account, and whether an agent writes for it.
    who: tuple[str, bool]

    def tell(self, message: bytes) -> None: ...


class RoomClosed(RuntimeError):
    """Another room may have the file by now: nothing goes in or out here."""


class _Unsteady(Exception):
    """Somebody may still be writing the file: it is looked at again."""


class Room:
    """The room is a copy of the file, and it has a number.

    A page keeps its text while the server is away and merges it when it is back. That is right only in
    the same room: in a new one every letter of the page would count as new, and the text stood twice.
    So the state of the room is kept, and a page with another number may not merge.

    One file has one room. Two would each take the saves of the other for edits from outside, and the text
    would stand twice; so a room holds a lock, which the system ends with the process.
    """

    def __init__(
        self, store: Store, again: float = AGAIN_AFTER_S, longest: float = LONGEST_S
    ):
        self.store, self._lock = store, store.lock()
        self._again, self._longest = again, longest
        #: Since when a change waits for its save.
        self._waits_since: float | None = None
        #: Whether pages changed the text since the last copy was put aside.
        self._typed = True
        #: Whether the file has all; and whether at least the state has.
        self.saved = self.kept = True
        #: Changes of the text so far, and how many of them the kept state has.
        self._changes = self._kept_changes = 0
        self.version = ""
        #: The newest text that was put aside, for the pages to show.
        self.copy = store.newest_copy()
        self._in_file = b"\0"
        #: Lines of the record that are not written yet.
        self._lines: list[str] = []
        #: Steps for the history of the section, not kept yet.
        self._steps: list[tuple[str, str, list[tuple[str, bool]]]] = []
        #: Whose changes are not in the file yet.
        self._by: set[tuple[str, bool]] = set()
        self.doc = Doc()
        self.text = self.doc.get("text", type=Text)
        self.people = Awareness(self.doc)
        self.writers: dict[Writer, set[int]] = {}
        self.joined: set[Writer] = set()
        self._saving = None
        #: The lock is given back.
        self.closed = False
        #: A save is under way, perhaps in a thread.
        self._busy = False
        #: What the file had at the last look, since when, and since when it moves.
        self._seen: tuple[str, float, float] | None = None
        kept = store.kept()
        if kept is None:
            self.number = uuid4().bytes
            self.on_disk = self._read()
            self.text += self.on_disk
            self._keep()()
        else:
            self.number, self.on_disk, state = _taken_apart(kept)
            # A page joins only when it hears the version of the file it has open.
            self.version = version_of(self.on_disk.encode())
            self.doc.apply_update(state)
            self._even()
        #: About what the kept state takes, in bytes. Exact after each save.
        self.size = len(self.doc.get_update())
        self.doc.observe(self._changed)
        self.take_in()
        if str(self.text) != self.on_disk:
            self._save_in(SAVE_AFTER_S)
        else:
            self._in_file = self.doc.get_state()

    def _even(self) -> None:
        """Take other line ends out: a room kept by an earlier release may have them."""
        text = str(self.text)
        found = [
            (at.start(), at.end(), "" if text[at.end() : at.end() + 1] == "\n" else "\n")
            for at in re.finditer("\r", text)
        ]
        if not found:
            return
        with self.doc.transaction():
            for i, j, new in reversed(in_bytes(text, found)):
                del self.text[i:j]
                if new:
                    self.text.insert(i, new)

    def close(self) -> None:
        """Save what is not saved, and let another process have the room."""
        try:
            self.save(sure=True)
        finally:
            self.closed = True
            if self._saving:
                self._saving.cancel()
            self._lock.close()

    @property
    def all_in_file(self) -> bool:
        # ``_seen``: the file had something else at the last look, perhaps half written.
        steady = self._seen is None
        return self.saved and steady and not self._busy and str(self.text) == self.on_disk

    @property
    def all_kept(self) -> bool:
        """Whether the state beside the file has every letter, if the file has not."""
        return self.kept and self._kept_changes == self._changes

    def _refuse_when_closed(self) -> None:
        if self.closed:
            raise RoomClosed("this room is closed")

    # -- writers ---------------------------------------------------------------

    def enter(self, writer: Writer) -> None:
        self._refuse_when_closed()
        self.writers[writer] = set()
        writer.tell(bytes([ROOM]) + self.number)

    def leave(self, writer: Writer) -> None:
        names = [n for n in self.writers.pop(writer, ()) if n in self.people.states]
        self.joined.discard(writer)
        if names:
            self.people.remove_awareness_states(names, "gone")
            self._tell(create_awareness_message(self.people.encode_awareness_update(names)))

    def hear(self, writer: Writer, message: bytes) -> None:
        if not message:
            return
        kind, body = message[0], message[1:]
        if kind == ROOM and body == self.number:
            self.joined.add(writer)
            writer.tell(create_sync_message(self.doc))
            if self.people.states:
                known = self.people.encode_awareness_update(list(self.people.states))
                writer.tell(create_awareness_message(known))
            writer.tell(self._said())
        elif writer not in self.joined:
            return  # a page of another room: nothing of it may be merged
        elif kind == YMessageType.SYNC:
            size = self.size
            answer = handle_sync_message(body, self.doc)
            if self.size != size:
                self._by.add(writer.who)
                self._typed = True
            if answer is not None:
                writer.tell(answer)
        elif kind == YMessageType.AWARENESS:
            before = set(self.people.states)
            self.people.apply_awareness_update(read_message(body), writer)
            self.writers[writer] |= set(self.people.states) - before
            self._tell(message, but=writer)

    def _tell(self, message: bytes, but: Writer | None = None) -> None:
        for writer in list(self.joined):
            if writer is not but:
                writer.tell(message)

    # -- the file --------------------------------------------------------------

    def _changed(self, event) -> None:
        self.size += len(event.update)
        self._changes += 1
        self._tell(create_update_message(event.update))
        now = time.monotonic()
        self._waits_since = self._waits_since or now
        left = self._waits_since + self._longest - now
        self._save_in(max(0.0, min(SAVE_AFTER_S, left)))

    def _save_in(self, seconds: float) -> None:
        if self._saving:
            self._saving.cancel()
        later = asyncio.get_running_loop().call_later
        self._saving = later(seconds, self._begin_save)

    def _begin_save(self) -> None:
        self._saving = self._waits_since = None
        if self._busy:
            self._save_in(SAVE_AFTER_S)
        else:
            # Held here, so that it is not forgotten before its end.
            self._task = asyncio.ensure_future(self.save_beside())

    def take_in(self) -> None:
        """Merge what somebody else wrote into the file."""
        _run(self._take_in())

    def _take_in(self) -> Steps:
        now = yield self.store.read
        yield from self._merge(now.decode())

    def _steady(self, content: bytes) -> bool:
        """Whether what is in the file now was there at the look before too.

        A program that empties the file and fills it again is not to look like
        somebody who deleted everything.
        """
        try:
            now = content.decode()
        except UnicodeDecodeError:
            now = None  # cut in the middle of a letter
        if now in (self.on_disk, str(self.text)):
            self._seen = None
            return True
        at = time.monotonic()
        seen, since, moves = self._seen or (None, at, at)
        if self._seen is None or now != seen:
            since = at
        self._seen = (now, since, moves)
        same_for, moves_for = at - since, at - moves
        whole = now is not None and same_for >= 0.9 * LOOK_EVERY_S
        # Remembered until it is merged: the save that follows a look asks again.
        return whole or moves_for >= UNSTEADY_FOR_S

    def _merge(self, now: str) -> Steps:
        if now == self.on_disk:
            return
        if now == str(self.text):
            self.on_disk, self.version = now, version_of(now.encode())
            return  # our own save, after which the server died; or the same words
        mine = str(self.text)
        # Other line ends stay out of the shared text; the save that follows evens the file.
        even = evened(now)
        found = yield lambda: plan(evened(self.on_disk), even, mine)
        copies = self._worth_a_copy(even, found)
        if copies:
            typed, self._typed = self._typed, False
            try:
                for text in copies:
                    yield lambda: self.store.set_aside(text)
                    self.copy = yield self.store.newest_copy
            except BaseException:
                self._typed = self._typed or typed  # the next try needs a copy too
                raise
        # From here on nobody types in between.
        before, later = self.on_disk, str(self.text)
        edits = list(in_bytes(later, rebased(found.edits, mine, later)))
        with self.doc.transaction():
            for i, j, text in edits:
                if j > i:
                    del self.text[i:j]
                if text:
                    self.text.insert(i, text)
        # Only now, with its words in the text: else the next save would write the
        # old text over them, or a page whose line breaks would name what it has not.
        self.on_disk, self.version = now, version_of(now.encode())
        self._note([], before, now)
        self._tell(self._said())

    def _worth_a_copy(self, now: str, found: Plan) -> list[bytes]:
        """What the merge with ``now`` could take from somebody.

        A program may have begun from an older text, and know nothing of what
        people typed since. One that saves again and again is not to push out
        the copy with their words: without new ones it leaves none.
        """
        mine = str(self.text)
        if found.rough:
            return [now.encode(), mine.encode()]  # the page shows the last one
        if found.removes and (self._typed or len(now) < len(self.on_disk) / 2):
            return [mine.encode()]
        return []

    def save(self, sure: bool = False) -> None:
        """Bring the text into the file. If that fails: say so, and try again.

        ``sure``: take the file as it is now, there is no time for a second look.
        """
        self._refuse_when_closed()
        with self._one_save() as done:
            _run(self._save(sure))
            done.append(True)

    async def save_beside(self) -> None:
        """The same, while the server goes on: the files are touched in a thread.

        Never break it off: a file that is written and not known to be would
        look like the work of somebody else.
        """
        while self._busy:
            await asyncio.sleep(0.05)
        self._refuse_when_closed()
        with self._one_save() as done:
            await _run_beside(self._save(False))
            done.append(True)

    @contextmanager
    def _one_save(self):
        if self._saving:
            self._saving.cancel()
        self._saving, self._busy, done = None, True, []
        try:
            yield done
        except _Unsteady:
            return self._save_in(LOOK_EVERY_S)
        except Exception as error:  # a host may have a store of its own
            log.warning("a text could not be saved: %s", type(error).__name__)
            self._save_in(self._again)
        finally:
            self._busy = False
        saved = bool(done)
        if saved or self.saved:
            self.saved = saved
            self._tell(self._said())

    def _said(self) -> bytes:
        said = {
            "saved": self.saved,
            "version": self.version,
            "has": self._in_file.hex(),
            # A deletion has no number in ``has``: this tells whether it is in.
            "open": str(self.text) != self.on_disk,
            "copy": self.copy,
        }
        return bytes([SAVED]) + json.dumps(said).encode()

    def _save(self, sure: bool) -> Steps:
        # The state comes before the file: whatever happens to the file, no letter
        # is lost, and a page that brings its letters again does not double them.
        self._even()
        self.kept = False
        yield from self._keep_all()
        self.kept = True
        now = yield self.store.read
        if not sure and not self._steady(now):
            raise _Unsteady
        if now != self.on_disk.encode():
            yield from self._merge(now.decode())
        while str(self.text) != self.on_disk:
            other = yield from self._write()
            if other is None:
                break
            if not sure:
                raise _Unsteady
            yield from self._merge(other.decode())
        else:
            self._in_file = self.doc.get_state()
        yield from self._keep_all()
        while self._lines:
            line = self._lines[0]
            yield lambda: self.store.note(line)
            self._lines.pop(0)
        while self._steps:
            step = self._steps[0]
            yield lambda: self.store.step(*step)
            self._steps.pop(0)

    def _write(self) -> Steps:
        """The text as it is now into the file; or what stands there by now instead."""
        before, text, has = self.on_disk, str(self.text), self.doc.get_state()
        by, self._by = self._by, set()
        keep = self._keep()
        # Nobody typed between these lines: the state has exactly the letters that go
        # into the file. Others in the file would be taken for somebody else after a crash.
        old, new, other = before.encode(), text.encode(), []

        def change(now: bytes) -> bytes:
            if now != old:
                other.append(now)
                raise _Unsteady
            return new

        try:
            yield keep
            self.version = yield lambda: self.store.change(change)
        except BaseException:
            self._by |= by
            if other:
                return other[0]
            raise
        self.on_disk, self._in_file = text, has
        self._note(sorted(by), before, text, self.version)
        return None

    def _note(self, by, before: str, after: str, version: str = "") -> None:
        """Who changed how much, and when. No name and no text: both can be asked for."""
        same, end = alike(before, after)
        said = {
            "at": round(time.time(), 1),
            "by": [{"account": account, "agent": agent} for account, agent in by],
            "added": len(after) - same - end,
            "removed": len(before) - same - end,
            "version": version,
        }
        self._lines.append(json.dumps(said))
        self._steps.append((before, after, list(by)))

    async def look(self) -> None:
        while True:
            await asyncio.sleep(LOOK_EVERY_S)
            if self._saving or self._busy:
                continue
            now = await asyncio.to_thread(self.store.read)
            if self._saving or self._busy or not self._steady(now):
                continue
            if now != self.on_disk.encode() or self._lines:
                self._begin_save()

    def _keep_all(self) -> Steps:
        changes = self._changes
        yield self._keep()
        self._kept_changes = changes

    def _keep(self) -> Step:
        """What writes the state as it is now."""
        state = self.doc.get_update()
        self.size = len(state)
        disk = self.on_disk.encode()
        kept = self.number + len(disk).to_bytes(4, "big") + disk + state
        return lambda: self.store.keep(kept)

    def _read(self) -> str:
        content = self.store.read()
        self.version = self.version or version_of(content)
        return content.decode()


def _run(steps: Steps) -> None:
    """Each step here and now."""
    result = error = None
    while True:
        try:
            step = steps.throw(error) if error else steps.send(result)
        except StopIteration:
            return
        result, error = _tried(step)


async def _run_beside(steps: Steps) -> None:
    """Each step in a thread; what is between them, here."""
    result = error = None
    while True:
        try:
            step = steps.throw(error) if error else steps.send(result)
        except StopIteration:
            return
        result, error = await asyncio.to_thread(_tried, step)


def _tried(step: Step) -> tuple[object, Exception | None]:
    try:
        return step(), None
    except Exception as error:
        return None, error
