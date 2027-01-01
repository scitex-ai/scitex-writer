#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_slot_queue.py

"""Who is next at the compile places of a server.

One person holds one place at most, however many projects and windows are open:
a second compile waits until the first has ended, also when a place is free.
Otherwise the order is by the time people asked, and everyone's first compile
goes before anyone's second. A newer preview takes over the place of the same
person's older one, for that is the section now on the screen; it never passes
a paper that was asked for before.

One small file per compile, in a folder only the host may open, so every
process of the host sees the same queue. A file whose owner stopped refreshing
it (a process that was killed) counts no longer.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import secrets
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Iterator, Optional

#: A ticket that was not refreshed for this long is left over.
STALE_SECONDS = 15.0
#: And one kept for the page's next try, for this long.
KEPT_SECONDS = 5.0
REFRESH_SECONDS = 2.0

#: ``kept``: nobody waits at the moment, but the page is about to ask again.
WAITING, RUNNING, KEPT = "waiting", "running", "kept"
PREVIEW = "content"
_LOCK = ".lock"

_PERSON: ContextVar[Optional[str]] = ContextVar("writer_compile_person", default=None)
_PAPER: ContextVar[Optional[tuple]] = ContextVar("writer_compile_paper", default=None)


def person_name(person) -> Optional[str]:
    """How a host's user is known here: ``user:<primary key>``, or the string given."""
    if person is None or isinstance(person, str):
        return person or None
    key = getattr(person, "pk", None)
    return None if key is None else f"user:{key}"


@contextmanager
def compiling_for(person) -> Iterator[None]:
    """Compiles in this block are *person*'s: a host's user object or a string.

    Context-local: enter it in the thread (or task) that does the work. Without
    it a project's compiles count as one person's, and compiles without a
    project count together as one more.
    """
    token = _PERSON.set(person_name(person))
    try:
        yield
    finally:
        _PERSON.reset(token)


@contextmanager
def standing_for(project, name: str) -> Iterator[None]:
    """Compiles in this block run on a copy of *project*, for its document *name*.

    The queue then sees the paper, not a new folder each time.
    """
    token = _PAPER.set((Path(project).resolve(), name))
    try:
        yield
    finally:
        _PAPER.reset(token)


def asked_for(project, name: str) -> tuple:
    """``(project, name)`` a compile stands under in the queue."""
    return _PAPER.get() or (project, name)


def current_person() -> Optional[str]:
    """The person of this block, to hand on to a thread."""
    return _PERSON.get()


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()


def person_digest(project) -> str:
    """The person of a compile, as a digest: no name and no path."""
    person = _PERSON.get()
    if person is None:
        person = f"project:{project}" if project is not None else "nobody"
    return _digest(person)


class Ticket:
    """One compile's place in the queue, from asking until its end."""

    def __init__(self, folder: Path, project, kind: str, name: str):
        self.folder = Path(folder)
        self.data = {
            "id": secrets.token_hex(16),
            "person": person_digest(project),
            "project": _digest(str(project)),
            "kind": kind,
            "what": _digest(f"{project}\0{kind}\0{name}"),
            "asked": time.time(),
            "state": WAITING,
            "slot": "",
        }
        self._written = float("-inf")
        with _locked(self.folder):
            # A preview whose turn did not come is asked for again: same place.
            for kept in tickets(self.folder):
                if kept["state"] == KEPT and all(
                    kept[field] == self.data[field] for field in ("person", "what")
                ):
                    self.data["asked"] = kept["asked"]
                    _path(self.folder, kept["id"]).unlink(missing_ok=True)
                    break
            self.refresh()

    @property
    def id(self) -> str:
        return self.data["id"]

    @property
    def path(self) -> Path:
        return _path(self.folder, self.id)

    def refresh(self, **changed) -> None:
        """Say that this compile is still there (cheap to call often)."""
        now = time.monotonic()
        if not changed and now - self._written < REFRESH_SECONDS:
            return
        self.data.update(changed)
        self._written = now
        temp = self.folder / f".{secrets.token_hex(8)}.tmp"
        temp.write_text(json.dumps({**self.data, "seen": time.time()}), "utf-8")
        os.replace(temp, self.path)

    def take(self, free: list, at_once: Optional[int] = None) -> Optional[int]:
        """The index of the slot in *free* whose turn it is for, else ``None``.

        *free* names the slots with a waiting worker, the one to take first in
        front. No more than *at_once* compiles run together, however many slots
        are free: the others are spare. The look at the queue and
        the claim are one step: two compiles can neither take one slot, nor two
        compiles of one person two.
        """
        self.refresh()
        with _locked(self.folder):
            every = tickets(self.folder)
            taken = {ticket["slot"] for ticket in every if ticket["state"] == RUNNING}
            open_slots = [i for i, slot in enumerate(free) if slot not in taken]
            next_ones = [t["id"] for t in _in_order(every) if not t["behind_own"]]
            turn = next_ones.index(self.id) if self.id in next_ones else None
            room = len(open_slots)
            if at_once is not None:
                room = min(room, at_once - running(every))
            if turn is None or turn >= room:
                return None
            index = open_slots[turn]
            self.refresh(state=RUNNING, slot=free[index])
            return index

    def back_to_the_line(self) -> None:
        """The slot was gone after all; wait on, at the old place."""
        self.refresh(state=WAITING, slot="")

    def keep(self) -> None:
        """Leave the place reserved for a moment: the page asks again."""
        self.refresh(state=KEPT)

    def leave(self) -> None:
        self.path.unlink(missing_ok=True)


def _path(folder: Path, name: str) -> Path:
    return folder / f"{name}.json"


@contextmanager
def _locked(folder: Path) -> Iterator[None]:
    """One process and thread of the host at a time; freed when it is killed."""
    descriptor = os.open(folder / _LOCK, os.O_RDWR | os.O_CREAT, 0o600)
    try:
        fcntl.flock(descriptor, fcntl.LOCK_EX)
        yield
    finally:
        os.close(descriptor)


_TEXTS = ("id", "person", "project", "kind", "what", "state", "slot")


def tickets(folder: Path) -> list:
    """Every ticket whose owner is still there; leftovers are removed."""
    try:
        entries = [Path(entry.path) for entry in os.scandir(folder)]
    except OSError:
        return []
    found = []
    for path in entries:
        if path.name == _LOCK:
            continue
        try:
            if path.suffix != ".json":
                if time.time() - path.stat().st_mtime > STALE_SECONDS:
                    path.unlink(missing_ok=True)
                continue
            data = json.loads(path.read_text("utf-8"))
            limit = KEPT_SECONDS if data["state"] == KEPT else STALE_SECONDS
            if time.time() - float(data["seen"]) > limit:
                path.unlink(missing_ok=True)
                continue
            texts = {name: str(data[name]) for name in _TEXTS}
            found.append({**texts, "asked": float(data["asked"])})
        except (OSError, ValueError, KeyError, TypeError):
            continue  # its own process has just taken it away
    return found


def running(every: list) -> int:
    """How many of these tickets have a slot."""
    return sum(ticket["state"] == RUNNING for ticket in every)


def _in_order(every: list) -> list:
    """The waiting tickets, the next one first, each with ``behind_own``."""
    at_work = {ticket["person"] for ticket in every if ticket["state"] == RUNNING}
    people: dict = {}
    for ticket in every:
        if ticket["state"] != RUNNING:
            people.setdefault(ticket["person"], []).append(ticket)
    ranked = []
    for person, own in people.items():
        own.sort(key=lambda ticket: (ticket["asked"], ticket["id"]))
        previews = [ticket for ticket in own if ticket["kind"] == PREVIEW]
        first = 1 if person in at_work else 0
        for turn, place in enumerate(own, start=first):
            # The newest preview stands where the person's oldest one stood.
            ticket = previews.pop() if place["kind"] == PREVIEW else place
            entry = {**ticket, "behind_own": turn > 0}
            ranked.append(((turn, place["asked"], ticket["id"]), entry))
    return [entry for _, entry in sorted(ranked, key=lambda pair: pair[0])]


def waiting(folder: Path) -> list:
    """The waiting tickets, the next one first."""
    return _in_order(tickets(folder))


def place_of(folder: Path, project, kind: str) -> Optional[dict]:
    """Where a project's compile stands while it waits, else ``None``.

    ``{"place", "waiting", "behind_own"}``; the last is true while another
    compile of the same person goes first.
    """
    line = waiting(folder)
    wanted = _digest(str(project))
    for index, ticket in enumerate(line):
        if ticket["project"] == wanted and ticket["kind"] == kind:
            return {
                "place": index + 1,
                "waiting": len(line),
                "behind_own": ticket["behind_own"],
            }
    return None


__all__ = [
    "KEPT",
    "RUNNING",
    "WAITING",
    "Ticket",
    "compiling_for",
    "current_person",
    "person_name",
    "place_of",
    "running",
    "tickets",
    "waiting",
]

# EOF
