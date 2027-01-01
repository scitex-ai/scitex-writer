#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_in_use.py

"""Who is editing a file now: one hold per file, which ends by time alone.

A hold only prevents that two write at once. It protects no text: that is what
the versions do (:mod:`scitex_sdk.file_versions`), with or without a hold. So
whatever goes wrong here means "no hold", and saving goes on.

It is a small file below the project, because a page, a program on the same
machine and one in a container of its own share nothing else. Everybody who can
write in the project can write that file too, so it is not trusted:

* an end that is more than :data:`LONGEST` seconds away is no hold,
* who it is counts only with the server's seal (:meth:`Hold.sealed_who`),
* a person can always take over (``over=True``).

Whether anybody has to wait for a hold is the server's choice (:func:`holding`).
By itself nobody does: the holds then only tell whether somebody is editing now
(``scitex-writer check-editing``), and two people in one section are kept apart
by the versions alone.

Nothing here follows a link, and git does not see the folder.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Iterator, Optional

from scitex_sdk.file_versions import update_below
from scitex_sdk.files_below import (
    exists_below,
    open_file_below,
    remove_below,
    write_below,
)
from scitex_sdk.host import AccessError, CapabilityUnavailable

__all__ = [
    "FOLDER",
    "HOLD_ENV",
    "LONGEST",
    "SECONDS",
    "Hold",
    "InUse",
    "all_below",
    "holding",
    "look",
    "release",
    "take",
]

#: Set to 1, only one person or program at a time edits a section.
HOLD_ENV = "SCITEX_WRITER_HOLD_SECTIONS"
#: Below the paper. A name with a dot: no file list and no export shows it.
FOLDER = "runtime/.in-use"
#: How long a hold lasts without a further sign.
SECONDS = 90
#: No hold is believed for longer than this.
LONGEST = 600
_MAX_BYTES = 4096
_KINDS = ("person", "ai")
NO_PAPER_BELOW = frozenset({".git", "node_modules", "__pycache__"})
_UNUSABLE = (OSError, AccessError, CapabilityUnavailable)

Seal = Callable[[str], str]


@dataclass(frozen=True)
class Hold:
    """One file is being edited. ``since`` and ``until`` are Unix times."""

    path: str
    holder: str
    kind: str
    since: float
    until: float
    who: str = ""
    #: The paper it was made in; a file from another one shows no name.
    paper: str = ""
    seal: str = ""

    def _text(self) -> str:
        fields = {**asdict(self), "seal": ""}
        return json.dumps(fields, sort_keys=True)

    def sealed_who(self, seal: Seal) -> str:
        """Who it is, or ``""`` when this server did not write exactly this."""
        import hmac

        given = self.seal.encode("utf-8", "replace")
        good = hmac.compare_digest(given, seal(self._text()).encode("utf-8"))
        return self.who if good else ""

    def is_of(self, holder: Optional[str]) -> bool:
        """Whether the page or program with the word ``holder`` has it."""
        return bool(holder) and self.holder == _word(holder)


class InUse(Exception):
    """Somebody else is editing ``path``; nothing was written."""

    code = "file_in_use"
    status = 423

    def __init__(self, path: str, hold: Hold):
        super().__init__("The file is in use by somebody else")
        self.path = path
        self.hold = hold


def holding() -> bool:
    """Whether this server keeps others out of a section somebody is editing."""
    return os.environ.get(HOLD_ENV, "").strip() == "1"


def look(root: Path, name: str, *, now: Optional[float] = None) -> Optional[Hold]:
    """The hold on ``name`` below ``root``, or None when it is free."""
    try:
        with open_file_below(root, _place(root, name)) as stream:
            data = stream.read(_MAX_BYTES + 1)
        return _read(data, root, name, _time(now))
    except _UNUSABLE:
        return None


def take(
    root: Path,
    name: str,
    holder: str,
    *,
    kind: str = "person",
    who: str = "",
    seal: Optional[Seal] = None,
    over: bool = False,
    now: Optional[float] = None,
) -> Optional[Hold]:
    """Begin a hold on ``name``, or go on with the own one.

    ``holder`` is a secret word of one page or program. ``over`` takes the file
    from somebody else. None when no hold can be kept here; then go on without.

    Raises:
        InUse: somebody else has it, and ``over`` is not set.
    """
    now, me = _time(now), _word(holder)
    made = {}

    def change(old: Optional[bytes]) -> bytes:
        current = _read(old, root, name, now)
        mine = current is not None and current.is_of(holder)
        if current is not None and not mine and not over:
            raise InUse(name, current)
        since = current.since if mine else now
        hold = Hold(name, me, kind, since, now + SECONDS, who, _paper(root))
        if seal is not None:
            hold = Hold(**{**asdict(hold), "seal": seal(hold._text())})
        made["hold"] = hold
        return json.dumps(asdict(hold)).encode("utf-8")

    try:
        hide_from_git(root)
        update_below(root, _place(root, name), change, parents=True)
    except _UNUSABLE:
        return None
    return made["hold"]


def release(root: Path, name: str, holder: str, *, now: Optional[float] = None) -> None:
    """End the own hold on ``name``; that of somebody else stays."""
    hold = look(root, name, now=now)
    if hold is None or not hold.is_of(holder):
        return
    try:
        remove_below(root, _place(root, name))
    except _UNUSABLE:
        pass  # it ends by itself


def papers_with(inside: str, folder: Path) -> Iterator[Path]:
    """The papers below ``folder`` that have the folder ``inside``, one below
    ``runtime``; follows no link.

    Raises:
        OSError: a folder could not be read, so nothing is known about it.
    """

    def stop(error: OSError) -> None:
        raise error

    for at, names, _ in os.walk(folder, onerror=stop):
        names[:] = [name for name in names if name not in NO_PAPER_BELOW]
        if "runtime" in names and (Path(at) / inside).is_dir():
            yield Path(at)


def all_below(folder: Path, *, now: Optional[float] = None) -> list[Hold]:
    """The holds of every paper below ``folder``; follows no link.

    Raises:
        OSError: a folder could not be read, so nothing is known about it.
    """
    found = []
    for paper in papers_with(FOLDER, folder):
        for path in (paper / FOLDER).glob("*.json"):
            try:
                with open_file_below(paper, f"{FOLDER}/{path.name}") as stream:
                    name = json.loads(stream.read(_MAX_BYTES + 1))["path"]
                hold = look(paper, name, now=now)
            except (*_UNUSABLE, ValueError, TypeError, KeyError, RecursionError):
                continue
            if hold is not None:
                found.append(hold)
    return found


def _time(now: Optional[float]) -> float:
    return time.time() if now is None else now


def _word(holder: str) -> str:
    """Not the word itself: whoever reads the file could go on in its name."""
    return hashlib.sha256(holder.encode("utf-8")).hexdigest()


def _paper(root: Path) -> str:
    """The same in every container the paper is mounted in, and another one in a
    copy of the paper."""
    return str(os.stat(root).st_ino)


def _place(root: Path, name: str) -> str:
    """In a copy of the paper it is another one: a hold that was copied along
    holds nothing there."""
    word = f"{_paper(root)}:{name}"
    return f"{FOLDER}/{hashlib.sha256(word.encode('utf-8')).hexdigest()}.json"


def hide_from_git(root: Path, folder: str = FOLDER) -> None:
    ignore = f"{folder}/.gitignore"
    if not exists_below(root, ignore):
        write_below(root, ignore, b"*\n", parents=True)


def _read(
    data: Optional[bytes], root: Path, name: str, now: float
) -> Optional[Hold]:
    """The hold in ``data`` when it is one, for ``name``, and not over."""
    if not data or len(data) > _MAX_BYTES:
        return None
    try:
        hold = Hold(**json.loads(data))
    except (ValueError, TypeError, RecursionError):
        return None
    words = (hold.path, hold.holder, hold.kind, hold.who, hold.paper, hold.seal)
    if not all(isinstance(word, str) for word in words):
        return None
    if not all(type(at) in (int, float) for at in (hold.since, hold.until)):
        return None
    # Compared as they are: a whole number can be too large to count with.
    if not (0 <= hold.since <= now + SECONDS and now < hold.until <= now + LONGEST):
        return None
    if hold.kind not in _KINDS:
        return None
    # Copied from another file or another paper: a hold without a name.
    if (hold.path, hold.paper) != (name, _paper(root)):
        return Hold(name, hold.holder, hold.kind, hold.since, hold.until)
    return hold


# EOF
