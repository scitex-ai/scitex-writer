"""A live connection as the server program gives it to us (ASGI): door, room and host together.

``serve(ask, rooms)`` is an ASGI application for one address. It needs no web
framework: ``ask(scope)`` says whose connection it is, about which file.
"""

from __future__ import annotations

import asyncio
import time
from pathlib import Path
from typing import Awaitable, Callable, NamedTuple, Optional

import scitex_logging as slogging

from ._door import FULL, HOST_AWAY, LINE_ENDS, LOOK_EVERY_S, NOT_ALLOWED, TOO_MUCH, Door
from ._host import Place
from ._room import LAST, MORE, PART, Room, all_in_the_file
from ._store import RoomElsewhere

log = slogging.getLogger(__name__)

#: A room is kept so long after its last page, for one that comes back at once.
STAY_S = 60.0
#: So much may wait for one page that takes nothing any more.
WAITING_BYTES = 20_000_000
#: A longer message goes in pieces: daphne sends none of more than 1 MiB, and says so
#: to nobody here. Never a shorter one: a page from before there were pieces refuses
#: them, and would go on without the words in them. The pieces are small, because a
#: page takes a line on which nothing arrives for a while for a dead one.
WHOLE_BYTES, PIECE_BYTES = 1_000_000, 100_000
#: So many texts at once, over all papers of this server.
OF_ONE_PERSON = 20

#: The state of a room has the deleted text too. After so long nobody comes back
#: with letters of that room; a page that does keeps them, beside the file's text.
FORGET_AFTER_S = 7 * 24 * 60 * 60.0

#: So long the host may take to say who may be in a text. Then it is a no. A busy
#: site needs seconds for a page, and is asked twice before a page has the text.
ANSWER_WITHIN_S = 10.0
#: So long an ending connection waits for the host's last answer.
LAST_ANSWER_S = 8.0
#: So many questions a host may leave open. Then it is not asked any more until one ends.
UNANSWERED = 20
#: And so many of them for one person, and about one text.
OF_ONE_ASKER = 3
ABOUT_ONE_TEXT = 10
#: Questions about who is in a text already have their own count, so that nobody at
#: the door can push them out.
UNANSWERED_INSIDE = 200

#: So long all rooms together may take for their last save before the server stops.
LAST_SAVE_S = 20.0
#: And the pages to hear that it stops. One that takes nothing any more is not waited for.
LAST_WORD_S = 1.0

Ask = Callable[[dict], Awaitable[Optional[Place]]]
#: The same question; ``True`` for a connection that is in a text already.
Asked = Callable[[dict, bool], Awaitable[Optional[Place]]]


class OtherLineEnds(ValueError):
    """The pages would count other places in this text than the server."""


class ServerStops(RuntimeError):
    """Nobody comes in any more. The page keeps its letters and comes back later."""


class NotSaved(NamedTuple):
    """A text that is not wholly in its file."""

    file: Path
    #: Every letter is in the state beside the file, and the next room has them all.
    kept: bool


class Rooms:
    """The open rooms of this server process, one for each file."""

    def __init__(
        self,
        stay: float = STAY_S,
        of_one_person: int = OF_ONE_PERSON,
        look_every: float = LOOK_EVERY_S,
    ):
        self.open: dict[Path, Room] = {}
        self.connections: set[_Connection] = set()
        self._stay = stay
        self.of_one_person, self.look_every = of_one_person, look_every
        self._looking: dict[Path, asyncio.Task] = {}
        #: A clock that runs, or the closing itself; both can be called off.
        self._closing: dict[Path, asyncio.TimerHandle | asyncio.Task] = {}
        #: Closed while their file had not all; and whether the state beside it has.
        self._left_unsaved: dict[Path, bool] = {}
        self.stopping = False
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def of(self, place: Place) -> Room:
        if self.stopping:
            raise ServerStops
        self._loop = asyncio.get_running_loop()
        file = place.store.key
        if file in self._closing:
            self._closing.pop(file).cancel()
        if file not in self.open:
            if b"\r" in place.store.read():
                raise OtherLineEnds
            self.open[file] = Room(place.store)
            self._left_unsaved.pop(file, None)
            try:
                place.store.forget_old(FORGET_AFTER_S, all_in_the_file)
            except Exception as error:  # no reason to keep anybody out
                log.warning("old states were not removed: %s", type(error).__name__)
        self._watch(file)
        return self.open[file]

    def _watch(self, file: Path) -> None:
        """See to it that somebody looks at the file. A look ends when it cannot be read."""
        if file not in self._looking or self._looking[file].done():
            self._looking[file] = asyncio.ensure_future(self._look(file))

    def of_person(self, account: str) -> int:
        """How many texts ``account`` has open. A host that names none counts none."""
        return sum(bool(account) and one.account == account for one in self.connections)

    def left(self, file: Path) -> None:
        if self.stopping:
            return
        room = self.open.get(file)
        if room and not room.writers and file not in self._closing:
            later = asyncio.get_running_loop().call_later
            self._closing[file] = later(self._stay, self._begin_close, file)

    def _begin_close(self, file: Path) -> None:
        self._closing[file] = asyncio.ensure_future(self._close(file))

    async def _close(self, file: Path) -> None:
        room = self.open.get(file)
        if room is None:
            self._closing.pop(file, None)
            return
        # A page that comes back meanwhile calls the closing off, never the save.
        await asyncio.shield(room.save_beside())
        self._closing.pop(file, None)
        if room.writers:
            return self._watch(file)
        if not room.kept:
            # Nobody but this room has the text: it stays until it can be kept.
            return self.left(file)
        del self.open[file]
        self._looking.pop(file).cancel()
        self._close_room(file, room)

    def _close_room(self, file: Path, room: Room) -> bool:
        """Close it; whether its file has all. If not, the next stop names it."""
        try:
            room.close()  # a save that fails in here is only logged there
        except Exception as error:
            log.warning("a room could not be saved: %s", type(error).__name__)
            self._left_unsaved[file] = room.all_kept
            return False
        if not room.all_in_file:
            self._left_unsaved[file] = room.all_kept
        return room.all_in_file

    async def save_and_close(self, within: float = LAST_SAVE_S) -> list[NotSaved]:
        """Before the server stops: save every room, and name those that could not be saved.

        From now on nobody comes in, and every page is told that the server is away: it
        keeps its letters and comes back. A room whose text is in the file is closed, so
        that the next process can have it. One that is named stays open and goes on
        trying: ask again, or stop all the same. If the stop is called off: ``open_again``.
        May be asked from any thread.
        """
        here = asyncio.get_running_loop()
        if self._loop not in (None, here):
            there = self.save_and_close(within)
            return await asyncio.wrap_future(asyncio.run_coroutine_threadsafe(there, self._loop))
        self.stopping = True
        end = here.time() + within
        doors = [asyncio.ensure_future(one.door.leave(HOST_AWAY)) for one in self.connections]
        if doors:
            await asyncio.wait(doors, timeout=min(LAST_WORD_S, within))
        for later in self._closing.values():
            later.cancel()
        self._closing.clear()
        rooms = dict(self.open)
        saves = [asyncio.ensure_future(self._last_save(*one, end)) for one in rooms.items()]
        if saves:
            # Not broken off when the time is over: a save must know its own end.
            await asyncio.wait(saves, timeout=max(0.0, end - here.time()))
        unsaved = [
            NotSaved(file, room.all_kept)
            for (file, room), save in zip(rooms.items(), saves)
            if not (save.done() and save.result())
        ]
        unsaved += [NotSaved(*one) for one in self._left_unsaved.items() if one[0] not in rooms]
        if unsaved:
            log.warning("%d texts could not be saved", len(unsaved))
        return unsaved

    async def _last_save(self, file: Path, room: Room, end: float) -> bool:
        """Whether the file has the whole text, and the room is closed."""
        try:
            await room.save_beside()
            while not room.all_in_file:
                if asyncio.get_running_loop().time() >= end:
                    return False
                await asyncio.sleep(0.1)
                await room.save_beside()
            if not self.stopping:  # called off meanwhile: the room is in use again
                return True
            del self.open[file]
            self._looking.pop(file).cancel()
            return self._close_room(file, room)
        except Exception as error:
            log.warning("a room could not be saved: %s", type(error).__name__)
            return False

    def open_again(self) -> None:
        """The server does not stop after all."""
        self.stopping = False
        for file in self.open:
            self._watch(file)
            self.left(file)

    async def _look(self, file: Path) -> None:
        """See what others write into the file. Without the file there is no room."""
        room = self.open[file]
        try:
            await room.look()
        except Exception as error:
            log.warning("a room lost its file: %s", type(error).__name__)
            for door in list(room.writers):
                await door.leave(HOST_AWAY)
            if self.stopping:
                return  # the last save says what became of it
            if file in self._closing:
                self._closing.pop(file).cancel()
            self._begin_close(file)


def in_pieces(message: bytes) -> list[bytes]:
    """The message as it goes over the line; the other end puts it together again."""
    if len(message) <= WHOLE_BYTES:
        return [message]
    starts = range(0, len(message), PIECE_BYTES)
    return [
        bytes([PART, MORE if at + PIECE_BYTES < len(message) else LAST]) + message[at : at + PIECE_BYTES]
        for at in starts
    ]


class _Connection:
    def __init__(self, scope, receive, send, ask: Asked, rooms: Rooms):
        self.scope, self.receive, self.send = scope, receive, send
        self.ask, self.rooms = ask, rooms
        self.outbox: asyncio.Queue = asyncio.Queue()
        self.waiting = 0
        self.closed = False
        self.file: Optional[Path] = None
        self.account = ""

    async def run(self) -> None:
        if (await self.receive())["type"] != "websocket.connect":
            return
        try:
            place = await self.ask(self.scope, False)
            room = place and self.rooms.of(place)
        except RoomElsewhere:
            log.warning("another process of the server has the room of this file")
            return await self._refuse(HOST_AWAY)
        except OtherLineEnds:
            return await self._refuse(LINE_ENDS)
        except Exception as error:  # whatever a host raises is no yes
            log.warning("no room for a connection: %s", type(error).__name__)
            return await self._refuse(HOST_AWAY)
        if place is None:
            return await self._refuse(NOT_ALLOWED)
        self.file = place.store.key
        self.account = place.rights.account
        if self.rooms.of_person(self.account) >= self.rooms.of_one_person:
            self.rooms.left(self.file)
            return await self._refuse(FULL)
        self.door = door = Door(room, self.tell, self.close, self._rights, time.monotonic)
        self.rooms.connections.add(self)
        await self.send({"type": "websocket.accept"})
        beside = [asyncio.ensure_future(self._send_all()), asyncio.ensure_future(self._look())]
        try:
            await door.come()
            while True:
                message = await self.receive()
                if message["type"] == "websocket.disconnect":
                    return
                await door.hear(message.get("bytes") or b"")
        finally:
            self.closed = True
            for task in beside:
                task.cancel()
            self.rooms.connections.discard(self)
            await door.leave()
            self.rooms.left(self.file)
            await asyncio.wait(beside)

    async def _refuse(self, code: int) -> None:
        # A page learns the reason only of a line that was open.
        await self.send({"type": "websocket.accept"})
        await self.close(code)

    def tell(self, message: bytes) -> None:
        self.waiting += len(message)
        self.outbox.put_nowait(message)
        if self.waiting > WAITING_BYTES and not self.closed:
            asyncio.ensure_future(self.door.leave(TOO_MUCH))

    async def close(self, code: int) -> None:
        if not self.closed:
            self.closed = True
            await self.send({"type": "websocket.close", "code": code})

    async def _rights(self):
        place = await self.ask(self.scope, True)
        if self.rooms.stopping:
            raise ServerStops
        same = place is not None and place.store.key == self.file
        return place.rights if same else None

    async def _send_all(self) -> None:
        while True:
            message = await self.outbox.get()
            for piece in in_pieces(message):
                if not self.closed:
                    await self.send({"type": "websocket.send", "bytes": piece})
            self.waiting -= len(message)

    async def _look(self) -> None:
        while True:
            await asyncio.sleep(self.rooms.look_every)
            await self.door.look()


def _to_its_end(ask: Ask, within: float) -> Asked:
    """``ask``, which is not broken off; who asked ends only after it.

    A host may answer in a thread that waits for a part of the answer from here.
    Broken off, or with the server stopped meanwhile, that part never comes, and
    the thread waits for ever. A server stops when its connections have ended.
    """

    #: Each with who asked it, and about which text.
    at_the_door: dict[asyncio.Task, tuple] = {}
    of_those_inside: dict[asyncio.Task, tuple] = {}

    def too_many(asker, inside: bool) -> bool:
        if inside:
            return len(of_those_inside) >= UNANSWERED_INSIDE
        who, what = asker
        askers = list(at_the_door.values())
        return (
            len(askers) >= UNANSWERED
            or sum(one[0] == who for one in askers) >= OF_ONE_ASKER
            or sum(one[1] == what for one in askers) >= ABOUT_ONE_TEXT
        )

    async def asked(scope, inside):
        asker = _asker(scope)
        if too_many(asker, inside):
            raise TimeoutError("the host has not answered for a while")
        task = asyncio.ensure_future(ask(scope))
        try:
            return await asyncio.wait_for(asyncio.shield(task), within)
        except asyncio.TimeoutError:
            open_questions = of_those_inside if inside else at_the_door
            open_questions[task] = asker  # it ends by itself, unheard
            task.add_done_callback(open_questions.pop)
            task.add_done_callback(_looked_at)
            raise
        except asyncio.CancelledError:
            await asyncio.wait({task}, timeout=LAST_ANSWER_S)
            if task.done():
                _looked_at(task)
            raise

    return asked


def _asker(scope) -> tuple[int, tuple]:
    """Who asks, as far as it is known before the answer, and about which text."""
    shown = [
        (name.lower(), value)
        for name, value in scope.get("headers", ())
        if name.lower() in (b"cookie", b"authorization")
    ]
    # A hash, so that no key is held longer than the request.
    return hash(tuple(shown)), (scope.get("path"), scope.get("query_string"))


def _looked_at(task: asyncio.Task) -> None:
    """Nobody is left to hear of what went wrong in it."""
    if not task.cancelled():
        task.exception()


def serve(ask: Ask, rooms: Rooms, answer_within: float = ANSWER_WITHIN_S):
    """The ASGI application for the address of the live connections."""
    ask = _to_its_end(ask, answer_within)

    async def application(scope, receive, send):
        await _Connection(scope, receive, send, ask, rooms).run()

    return application
