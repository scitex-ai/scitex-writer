"""The files of a room (:mod:`scitex_writer._together`) in a paper."""

from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Callable, Optional
from urllib.parse import quote

from scitex_sdk.files_below import (
    append_below,
    open_folder_below,
    read_below,
    write_below,
)

from .._together._store import (
    RoomElsewhere,
    copy_name,
    held,
    is_copy,
    newest,
    old_copies,
)
from ._history import Hand, remember
from ._in_use import hide_from_git
from ._workspace_files import WorkspaceFiles

#: Below the paper, like the signs of who is editing: no file list, no export
#: and no git shows it. The state holds the text, deleted text too.
FOLDER = "runtime/.together"


class WriterStore:
    """The section ``name`` of a paper. Nothing here follows a link out of it."""

    def __init__(self, files: WorkspaceFiles, name: str):
        self._files, self._name = files, name
        self._paper, inside = files.place_of_hold(name)
        self.key: Path = self._paper / inside
        self._state = f"{FOLDER}/{quote(inside, safe='')}.room"

    def read(self) -> bytes:
        return read_below(*self._files.place(self._name, self._files.workspace))

    def change(self, change: Callable[[bytes], bytes]) -> str:
        def checked(old: Optional[bytes]) -> bytes:
            if old is None:
                raise FileNotFoundError(self._name)
            return change(old)

        return self._files.change(self._name, checked, self._files.workspace)

    def kept(self) -> Optional[bytes]:
        try:
            return read_below(self._paper, self._state)
        except FileNotFoundError:
            return None

    def keep(self, state: bytes) -> None:
        hide_from_git(self._paper, FOLDER)
        write_below(self._paper, self._state, state, parents=True)

    def set_aside(self, text: bytes) -> None:
        hide_from_git(self._paper, FOLDER)
        place = self._state + ".copies"
        write_below(self._paper, f"{place}/{copy_name()}", text, parents=True)
        with open_folder_below(self._paper, place) as folder:
            for old in old_copies(os.listdir(folder)):
                os.unlink(old, dir_fd=folder)

    def newest_copy(self) -> str:
        try:
            with open_folder_below(self._paper, self._state + ".copies") as folder:
                return newest(os.listdir(folder))
        except FileNotFoundError:
            return ""

    def copy(self, name: str) -> bytes:
        """What was put aside under ``name``. ``FileNotFoundError``: nothing."""
        if not is_copy(name):
            raise FileNotFoundError(name)
        return read_below(self._paper, f"{self._state}.copies/{name}")

    def forget_old(self, seconds: float, needless: Callable[[bytes], bool]) -> None:
        forget_old(self._paper, seconds, needless)

    def note(self, line: str) -> None:
        hide_from_git(self._paper, FOLDER)
        append_below(self._paper, self._state + ".edits", line + "\n", parents=True)

    def step(self, before: str, after: str, by: list[Hand]) -> None:
        remember(self._files, self._name, by)(before.encode(), after.encode())

    def lock(self):
        hide_from_git(self._paper, FOLDER)
        append_below(self._paper, self._state + ".lock", "", parents=True)
        with open_folder_below(self._paper, FOLDER) as folder:
            return _lock(folder, Path(self._state).name + ".lock")


def forget_old(
    paper: Path,
    seconds: float,
    needless: Callable[[bytes], bool],
    *,
    trial: bool = False,
) -> tuple[int, int]:
    """Remove the states of ``paper`` that are ``needless``, closed, and so long untouched.

    Returns how many there were, and how many could not be read; these stay.
    With ``trial`` nothing is removed.
    """
    old = unread = 0
    with open_folder_below(paper, FOLDER) as folder:
        for name in os.listdir(folder):
            if not name.endswith(".room") or _untouched(name, folder) < seconds:
                continue
            try:
                with _lock(folder, name + ".lock"):
                    if not needless(read_below(paper, f"{FOLDER}/{name}")):
                        continue
                    if not trial:
                        os.unlink(name, dir_fd=folder)
                    old += 1
            except RoomElsewhere:
                continue  # somebody is in the room
            except Exception:  # one that is broken does not keep the others
                unread += 1
    return old, unread


def _lock(folder: int, name: str):
    flags = os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC
    return held(os.fdopen(os.open(name, flags, 0o600, dir_fd=folder), "r+b"))


def _untouched(name: str, folder: int) -> float:
    """For how many seconds."""
    return time.time() - os.stat(name, dir_fd=folder, follow_symlinks=False).st_mtime
