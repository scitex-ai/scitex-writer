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
from collections.abc import Iterator
from pathlib import Path
from typing import BinaryIO, Optional, Union

from scitex_sdk.files_below import (
    append_below,
    exists_below,
    make_folder_below,
    open_file_below,
    open_folder_below,
    write_below,
)
from scitex_sdk.host import AccessError

PathLike = Union[str, Path]

__all__ = ["AccessError", "UNREADABLE", "WorkspaceFiles"]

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
        write_below(folder, below, data, parents=True)

    def write_text(
        self, name: PathLike, text: str, inside: Optional[Path] = None
    ) -> None:
        self.write_bytes(name, text.encode("utf-8"), inside)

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
            with open_folder_below(*self.place(folder)) as opened:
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


# EOF
