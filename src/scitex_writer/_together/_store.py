"""Where a room has its text, its state and its record. The host may have a way of its own."""

from __future__ import annotations

import fcntl
import hashlib
import os
import time
from pathlib import Path
from typing import Callable, Iterable, Optional, Protocol


#: So many copies of one text, of what other programs removed.
COPIES = 20


def version_of(content: bytes) -> str:
    """The version of a file with ``content``, as every save of ours names it."""
    return f"sha256:{hashlib.sha256(content).hexdigest()}"


class RoomElsewhere(RuntimeError):
    """Another server process has the room of this file."""


class Closable(Protocol):
    def close(self) -> None: ...


class Store(Protocol):
    """One text. ``key`` is the same for everybody who means the same file."""

    key: Path

    def read(self) -> bytes: ...

    def change(self, change: Callable[[bytes], bytes]) -> str:
        """Write ``change(bytes now)`` while no other save can come between; the new version."""

    def kept(self) -> Optional[bytes]:
        """The state of the room before, or None."""

    def keep(self, state: bytes) -> None: ...

    def set_aside(self, text: bytes) -> None:
        """Keep a copy of ``text``, and the newest ``COPIES`` of them."""

    def newest_copy(self) -> str:
        """The name of the copy put aside last, or nothing."""

    def forget_old(self, seconds: float, needless: Callable[[bytes], bool]) -> None:
        """Remove states of rooms beside this one: ``needless``, closed, and so long untouched."""

    def note(self, line: str) -> None:
        """Add a line to the record."""

    def step(self, before: str, after: str, by: list[tuple[str, bool]]) -> None:
        """The file was ``before`` and is ``after``, by these accounts and agents."""

    def lock(self) -> Closable:
        """Held until it is closed or the process ends; else ``RoomElsewhere``."""


class PathStore:
    """Files at their paths, on a person's own machine."""

    def __init__(self, file: Path, state: Optional[Path] = None):
        self.key, self._state = file, state or file.with_name(file.name + ".room")
        self._state.parent.mkdir(parents=True, exist_ok=True)

    def read(self) -> bytes:
        return self.key.read_bytes()

    def change(self, change):
        new = change(self.key.read_bytes())
        _replace(self.key, new)
        return version_of(new)

    def kept(self):
        try:
            return self._state.read_bytes()
        except FileNotFoundError:
            return None

    def keep(self, state):
        _replace(self._state, state)

    def set_aside(self, text):
        folder = self._state.with_name(self._state.name + ".copies")
        folder.mkdir(exist_ok=True)
        _replace(folder / copy_name(), text)
        for old in old_copies(path.name for path in folder.iterdir()):
            (folder / old).unlink()

    def newest_copy(self):
        folder = self._state.with_name(self._state.name + ".copies")
        return newest(path.name for path in folder.glob("*.tex"))

    def forget_old(self, seconds, needless):
        """Nothing: on a person's own machine the states are that person's."""

    def note(self, line):
        with self._state.with_name(self._state.name + ".edits").open("a") as record:
            record.write(line + "\n")

    def step(self, before, after, by):
        """A folder on a person's own machine has no history here."""

    def lock(self):
        return held(self._state.with_name(self._state.name + ".lock").open("ab"))


def copy_name() -> str:
    """The time, so that names in order are copies in order."""
    return f"{time.time_ns()}.tex"


def newest(names: Iterable[str]) -> str:
    return max(filter(is_copy, names), default="")


def is_copy(name: str) -> bool:
    number, dot, kind = name.partition(".")
    return number.isdecimal() and number.isascii() and kind == "tex"


def old_copies(names: Iterable[str]) -> list[str]:
    return sorted(filter(is_copy, names))[:-COPIES]


def held(lock):
    """``lock``, an open file, for this process alone."""
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lock.close()
        raise RoomElsewhere from None
    return lock


def _replace(file: Path, content: bytes) -> None:
    new = file.with_name(f".{file.name}.{os.getpid()}.new")
    new.write_bytes(content)
    os.replace(new, file)
