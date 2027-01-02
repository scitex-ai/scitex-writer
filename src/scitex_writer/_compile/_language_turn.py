#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_language_turn.py

"""How much of a server's disk the copies for translations may take.

A translation is built in a copy of the whole paper, and the copy is made before
the build stands in the queue of the compile places. So the copies have a turn
of their own: one for a person, and together no more than there are places. A
paper over the limits of a compile place is not copied. Without compile places
(a person's own computer) there is neither.
"""

from __future__ import annotations

import fcntl
import os
import time
from contextlib import contextmanager
from typing import Callable, Iterator, Optional

from ._by_itself import go_on
from ._slot_files import COPY_BYTES, COPY_FILES, SlotUnavailable
from ._slot_queue import person_digest
from ._slot_words import SERVER_BUSY, TOO_LARGE

LOOK_EVERY_S = 0.1


@contextmanager
def copy_turn(workspace, wait_seconds: Optional[float] = None) -> Iterator[bool]:
    """Wait until a copy of *workspace* may be made; hold the turn until its end.

    Raises :class:`SlotUnavailable` when the turn does not come in time. The
    locks end with the process, so a killed build leaves none.
    """
    from ._slots import QUEUE_SECONDS, at_once, configured_slots, private_folder

    slots = configured_slots()
    if not slots:
        yield True
        return
    folder = private_folder(slots[0])
    end = time.monotonic() + (QUEUE_SECONDS if wait_seconds is None else wait_seconds)
    own = [folder / f"copy-of-{person_digest(workspace)}.lock"]
    shared = [folder / f"copy-{number}.lock" for number in range(at_once(slots))]
    with _one_of(own, end), _one_of(shared, end):
        yield True


@contextmanager
def _one_of(locks: list, end: float) -> Iterator[None]:
    while True:
        go_on()
        for path in locks:
            descriptor = os.open(path, os.O_RDWR | os.O_CREAT, 0o600)
            try:
                fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                os.close(descriptor)
                continue
            try:
                yield
            finally:
                os.close(descriptor)
            return
        if time.monotonic() >= end:
            raise SlotUnavailable(SERVER_BUSY)
        time.sleep(LOOK_EVERY_S)


def size_limit() -> Callable[[int], None]:
    """Called with the size of each file before it is copied; refuses too much."""
    from ._slots import configured_slots

    if not configured_slots():
        return lambda size: None
    seen = {"files": 0, "bytes": 0}

    def count(size: int) -> None:
        seen["files"] += 1
        seen["bytes"] += size
        if seen["files"] > COPY_FILES or seen["bytes"] > COPY_BYTES:
            limit = f"{COPY_FILES} files and {COPY_BYTES // 1024**2} MB"
            raise SlotUnavailable(TOO_LARGE, f"the limit is {limit}")

    return count


__all__ = ["copy_turn", "size_limit"]

# EOF
