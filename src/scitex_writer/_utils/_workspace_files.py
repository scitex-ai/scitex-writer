#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_workspace_files.py

"""Files of a writer workspace, read and written inside its project.

A workspace holds links of its own: a project figure in ``caption_and_media``
points at the file the figure tool made, ``contents/latex_styles`` at
``00_shared``. So a name is resolved ONCE, its real place must be inside the
project, and that real place is then opened folder by folder without following
a link (:mod:`scitex_sdk.files_below`): what was checked is what is used.

Which files a workspace may use is the compile's rule
(:func:`scitex_writer._compile._confine.confinement_root`): in a process that
serves other people's projects, the project; on a person's own machine a link
to, say, a shared reference library is ordinary and is followed.
"""

from __future__ import annotations

import fnmatch
import os
import uuid
from collections.abc import Callable, Iterator
from contextlib import contextmanager, nullcontext
from pathlib import Path
from typing import BinaryIO, Optional, Union

from scitex_logging import getLogger
from scitex_sdk.file_versions import (
    NO_FILE,
    FileChanged,
    file_version,
    save_below,
    update_below,
)
from scitex_sdk.files_below import (
    append_below,
    exists_below,
    make_folder_below,
    open_file_below,
    open_folder_below,
    write_below,
)
from scitex_sdk.host import AccessError, CapabilityUnavailable

from ._in_use import InUse, holding, look
from ._manuscript_lock import has_no_place_for_revisions, manuscript_lock

logger = getLogger(__name__)

PathLike = Union[str, Path]
#: Told the bytes before (None: no file) and after a save that succeeded.
Written = Callable[[Optional[bytes], bytes], None]

__all__ = ["AccessError", "UNREADABLE", "WorkspaceFiles"]

_said_without_lock = False

#: What reading a file that is not there, or not the project's, raises.
UNREADABLE = (OSError, AccessError)


class WorkspaceFiles:
    """The files of one workspace. Its place is resolved here, once.

    Every name is relative to the workspace. ``AccessError`` refuses a name
    whose real place is outside the project; ``FileNotFoundError`` says that
    nothing is there.
    """

    def __init__(self, workspace: PathLike):
        from .._compile._confine import confinement_root, links_refused

        self.workspace = Path(workspace).resolve()
        self.root = confinement_root(self.workspace) if links_refused() else None

    def place(self, name: PathLike, inside: Optional[Path] = None) -> tuple[Path, str]:
        """``(folder, name below it)`` of the real place of ``name``.

        ``inside`` narrows the project to one folder of it, and holds on a
        person's own machine too.
        """
        real = (self.workspace / name).resolve()
        for allowed in (inside, self.root):
            if allowed is not None and not real.is_relative_to(allowed):
                raise AccessError("File must be inside this project", 403)
        top = self.root or inside
        if top is None:
            return real.parent, real.name
        return top, real.relative_to(top).as_posix()

    def place_of_hold(self, name: PathLike) -> Optional[tuple[Path, str]]:
        """``(paper, name in it)``, where a hold on ``name`` is kept.

        The workspace may be a folder of a paper, for example the one of its
        tables: the paper is then the nearest folder above with ``00_shared``.
        None for a file outside the paper: that is never held.
        """
        real = (self.workspace / name).resolve()
        above = (self.workspace, *self.workspace.parents)
        papers = (folder for folder in above if (folder / "00_shared").is_dir())
        folder = next(papers, self.workspace)
        if not real.is_relative_to(folder) or real == folder:
            return None
        return folder, real.relative_to(folder).as_posix()

    def refuse_if_held(self, name: PathLike, holder: Optional[str] = None) -> None:
        """``InUse`` when somebody other than ``holder`` is editing ``name``."""
        place = self.place_of_hold(name) if holding() else None
        hold = look(*place) if place else None
        if hold is not None and not hold.is_of(holder):
            raise InUse(str(name), hold)

    def is_file(self, name: PathLike, inside: Optional[Path] = None) -> bool:
        """Whether ``name`` is a regular file of the project."""
        try:
            with open_file_below(*self.place(name, inside)):
                return True
        except UNREADABLE:
            return False

    def exists(self, name: PathLike) -> bool:
        """Whether something of the project is at ``name``."""
        folder, below = self.place(name)
        return below == "." or exists_below(folder, below)

    def open(self, name: PathLike, inside: Optional[Path] = None) -> BinaryIO:
        """``name``, open for reading bytes; the caller closes it."""
        with open_file_below(*self.place(name, inside)) as stream:
            return os.fdopen(os.dup(stream.fileno()), "rb")

    def read_bytes(self, name: PathLike, inside: Optional[Path] = None) -> bytes:
        with self.open(name, inside) as stream:
            return stream.read()

    def read_text(
        self, name: PathLike, *, errors: str = "strict", inside: Optional[Path] = None
    ) -> str:
        """The text of ``name`` (UTF-8, any line ends)."""
        text = self.read_bytes(name, inside).decode("utf-8", errors)
        return text.replace("\r\n", "\n").replace("\r", "\n")

    def write_bytes(
        self, name: PathLike, data: bytes, inside: Optional[Path] = None
    ) -> None:
        """Put ``data`` at ``name`` in one step; missing folders are made."""
        folder, below = self.place(name, inside)
        if self.root is None and inside is None:
            folder.mkdir(parents=True, exist_ok=True)
        with self.draft_lock(name, folder / below):
            write_below(folder, below, data, parents=True)

    def replace_entry(self, name: str, data: bytes) -> None:
        """Put ``data`` at ``name`` itself: a link there gives way to the new
        file, and what it points at stays as it is."""
        self._put(name, lambda path: path.write_bytes(data))

    def link_entry(self, name: str, to: Path) -> None:
        """Put a link to the file ``to`` at ``name`` itself. It is relative, so
        it holds when the project is moved or cloned."""
        self._put(name, lambda path: os.symlink(os.path.relpath(to, path.parent), path))

    def _put(self, name: str, make) -> None:
        folder, below = self.place(Path(name).parent)
        target = (folder / below).resolve() / Path(name).name
        unfinished = target.with_name(f".writing-{uuid.uuid4().hex}")
        try:
            make(unfinished)
            with self.draft_lock(name, target):
                os.replace(unfinished, target)
        finally:
            unfinished.unlink(missing_ok=True)

    def write_text(
        self, name: PathLike, text: str, inside: Optional[Path] = None
    ) -> None:
        self.write_bytes(name, text.encode("utf-8"), inside)

    def read_versioned(
        self, name: PathLike, inside: Optional[Path] = None
    ) -> tuple[str, str]:
        """``(text, version)`` of ``name``, both of the same bytes.

        The text has its line ends made equal; the version is of the bytes on
        disk, so it is the one the next save is compared with.
        """
        data = self.read_bytes(name, inside)
        text = data.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        return text, file_version(data)

    def save(
        self,
        name: PathLike,
        data: bytes,
        *,
        expected: Optional[str] = None,
        inside: Optional[Path] = None,
        holder: Optional[str] = None,
        unlinked: bool = False,
        written: Optional[Written] = None,
    ) -> str:
        """Put ``data`` at ``name`` and return the new version.

        ``expected`` is the version the data is based on (``"none"``: a new
        file). ``FileChanged`` says that the file has another one now, and
        ``FileBusy`` that another save did not end in time; nothing is written
        then. Without ``expected`` the file is replaced whatever it holds.

        ``InUse`` says that somebody is editing the file now. ``holder`` is the
        word of the page that saves: its own hold does not stop it.

        ``unlinked`` refuses (``AccessError``) a name with a link on its way.
        """
        if unlinked and expected is None:
            raise ValueError("unlinked needs the version the data is based on")
        if expected is None:
            return self.change(name, lambda _old: data, inside, holder, written)

        def checked(old: Optional[bytes]) -> bytes:
            current = NO_FILE if old is None else file_version(old)
            if current != expected:
                raise FileChanged(current, expected=expected, path=str(name))
            return data

        folder, below = self._place_to_write(name, inside)
        if unlinked and folder / below != self.workspace / name:
            raise AccessError("A link leads to another file", 403)
        self.refuse_if_held(name, holder)
        # Its version says what it holds: after the save this is what was there.
        before = _bytes_now(folder / below) if written else None
        try:
            with self.draft_lock(name, folder / below):
                version = save_below(
                    folder, below, data, expected=expected, parents=True
                )
        except FileChanged as changed:
            changed.path = str(name)  # as the caller named it
            raise
        except CapabilityUnavailable:
            if self.root is not None:
                raise
            version = self._change_without_lock(name, checked, inside)
        if written:
            written(before, data)
        return version

    def change(
        self,
        name: PathLike,
        change: Callable[[Optional[bytes]], bytes],
        inside: Optional[Path] = None,
        holder: Optional[str] = None,
        written: Optional[Written] = None,
    ) -> str:
        """Write ``change(bytes now, or None)`` at ``name``; the new version.

        ``written`` is told the bytes before and after, once they are written.

        Nobody else who saves through here can write in the same folder
        meanwhile, so an addition to a list never drops another one. When
        ``change`` raises, nothing is written. ``InUse`` as in :meth:`save`.
        """
        folder, below = self._place_to_write(name, inside)
        self.refuse_if_held(name, holder)
        seen: list = []

        def seeing(old: Optional[bytes]) -> bytes:
            seen[:] = [old, change(old)]
            return seen[1]

        try:
            with self.draft_lock(name, folder / below):
                version = update_below(folder, below, seeing, parents=True)
        except CapabilityUnavailable:
            if self.root is not None:
                raise
            version = self._change_without_lock(name, seeing, inside)
        if written:
            written(*seen)
        return version

    def draft_lock(self, name: PathLike, target: Optional[Path] = None):
        """Keep a Writer draft change in order with proposal publication."""
        if target is None:
            target = Path(*self.place(name))
        paper = next(
            (
                path
                for path in (self.workspace, *self.workspace.parents)
                if (path / "00_shared").is_dir()
            ),
            self.workspace,
        )
        if has_no_place_for_revisions(paper):
            return nullcontext()
        if target.is_relative_to(paper) and (paper / "00_shared").is_dir():
            if target.relative_to(paper).parts[:1] != ("runtime",):
                return self._lock_draft(paper, target)
        filed_as = Path(os.path.normpath(self.workspace / name))
        if filed_as.is_relative_to(paper) and filed_as.relative_to(paper).parts[:1] in (
            ("00_shared",),
            ("01_manuscript",),
            ("02_supplementary",),
        ):
            return self._lock_draft(paper, target)
        return nullcontext()

    @contextmanager
    def _lock_draft(self, paper: Path, target: Path):
        with manuscript_lock(paper, required=self.root is not None):
            if target.suffix == ".tex":
                from ._proposals import ProposalBook

                files = self if self.workspace == paper else WorkspaceFiles(paper)
                ProposalBook(files).recover_draft_writes(target)
            yield

    def _place_to_write(self, name, inside) -> tuple[Path, str]:
        folder, below = self.place(name, inside)
        if self.root is None and inside is None:
            folder.mkdir(parents=True, exist_ok=True)
        return folder, below

    def _change_without_lock(self, name, change, inside) -> str:
        """On a person's own machine whose system cannot lock a folder.

        The version is still compared, only not kept until the file is
        written. A process that serves several people never works like this.
        """
        global _said_without_lock
        if not _said_without_lock:
            _said_without_lock = True
            logger.warning("This system cannot lock a folder; saving without a lock")
        folder, below = self.place(name, inside)
        target = folder / below
        new = change(target.read_bytes() if target.exists() else None)
        target.parent.mkdir(parents=True, exist_ok=True)
        unfinished = target.with_name(f".writing-{uuid.uuid4().hex}")
        try:
            unfinished.write_bytes(new)
            os.replace(unfinished, target)
        finally:
            unfinished.unlink(missing_ok=True)
        return file_version(new)

    def append_text(self, name: PathLike, text: str) -> None:
        """Add ``text`` at the end of ``name``, which is made if missing."""
        folder, below = self.place(name)
        if self.root is None:
            folder.mkdir(parents=True, exist_ok=True)
        append_below(folder, below, text, parents=True)

    def names(self, folder: PathLike, pattern: str) -> list[str]:
        """The names matching ``pattern`` in ``folder``, sorted.

        Empty when the folder is missing or is not the project's: the names in
        another project's folder are not listed either.
        """
        try:
            top, below = self.place(folder)
            if below == ".":  # the project folder itself
                return sorted(fnmatch.filter(os.listdir(top), pattern))
            with open_folder_below(top, below) as opened:
                return sorted(fnmatch.filter(os.listdir(opened), pattern))
        except UNREADABLE:
            return []

    def texts(
        self, folder: PathLike, pattern: str, *, errors: str = "strict"
    ) -> Iterator[tuple[str, str]]:
        """``(file name, text)`` of the files ``pattern`` in ``folder``, sorted.

        A file that is not the project's is left out.
        """
        for name in self.names(folder, pattern):
            try:
                yield name, self.read_text(Path(folder) / name, errors=errors)
            except UNREADABLE:
                continue

    def open_folder(self, name: PathLike):
        """Context manager: the folder ``name``, made if missing, as an open
        descriptor for ``dir_fd`` and for the ``files_below`` functions."""
        folder, below = self.place(name)
        if self.root is None:
            (folder / below).mkdir(parents=True, exist_ok=True)
        else:
            made = Path()
            for part in Path(below).parts:
                made /= part
                try:
                    make_folder_below(folder, made.as_posix())
                except FileExistsError:
                    pass
        return open_folder_below(folder, below)


def _bytes_now(path: Path) -> Optional[bytes]:
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


# EOF
