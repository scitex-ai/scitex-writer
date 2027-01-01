#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_language_files.py

"""The files of a translation build: from the paper into the copy, and back.

Two sides. The paper belongs to a person and may change while it is read: its
folders are opened one by one without following a link, and its files are read
from what was opened, never by name a second time. The copy belongs to the
build alone, but holds the paper's links: what a link there shows is judged by
:class:`WorkspaceFiles` like any other name of the paper.
"""

from __future__ import annotations

import os
import shutil
import stat
import uuid
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional

from scitex_sdk.files_below import open_file_below, open_folder_below

from .._utils._workspace_files import UNREADABLE, AccessError, WorkspaceFiles

_READ = os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC


def real_folder(files: WorkspaceFiles, name: Path) -> Optional[Path]:
    """The real place of the paper's folder ``name``; None when it has none.

    A folder outside what the paper may use counts as none.
    """
    try:
        with _opened(files, name) as (place, _):
            return place
    except UNREADABLE:
        return None


@contextmanager
def _opened(files: WorkspaceFiles, name: Path) -> Iterator[tuple[Path, int]]:
    """``(real place, descriptor)`` of a folder of the paper."""
    top, below = files.place(name)
    if below == ".":
        folder = os.open(top, _READ | os.O_DIRECTORY)
        try:
            yield top, folder
        finally:
            os.close(folder)
    else:
        with open_folder_below(top, below) as folder:
            yield top / below, folder


def lay(
    files: WorkspaceFiles,
    name: Path,
    copy: Path,
    skip=(),
    leave=(),
    count=lambda size: None,
) -> None:
    """Copy the paper's folder ``name`` over ``copy``; what was there gives way.

    ``skip``: names at its top; ``leave``: files below it, as posix paths;
    ``count`` hears the size of each file before it is copied, and may refuse.
    """
    with _opened(files, name) as (source, opened):
        for folder, names, others, at in os.fwalk(
            ".", dir_fd=opened, follow_symlinks=False, onerror=_stop
        ):
            here = Path(folder)
            if here == Path():
                names[:] = [n for n in names if n not in skip]
                others = [n for n in others if n not in skip]
            others = [n for n in others if (here / n).as_posix() not in leave]
            for entry in [*names, *others]:
                new = copy / here / entry
                info = os.stat(entry, dir_fd=at, follow_symlinks=False)
                kind = info.st_mode
                if stat.S_ISLNK(kind):
                    _clear(new)
                    link = source / here / entry
                    to = os.readlink(entry, dir_fd=at)
                    new.symlink_to(_new_target(link, to, files, source, copy, new))
                elif stat.S_ISDIR(kind):
                    own_folder(files, copy, new)
                elif stat.S_ISREG(kind):
                    count(info.st_size)
                    if new.is_symlink():
                        new.unlink()  # it may open the person's own file
                    _copy(entry, at, new)


def _stop(error: OSError) -> None:
    raise error


def _clear(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def _copy(entry: str, folder: int, new: Path) -> None:
    """The regular file ``entry`` of an open folder, with its mode and time."""
    fd = os.open(entry, _READ, dir_fd=folder)
    with os.fdopen(fd, "rb") as old:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode):
            raise AccessError("Only regular files can be used", 403)
        with open(new, "wb") as out:
            shutil.copyfileobj(old, out)
    os.chmod(new, stat.S_IMODE(info.st_mode))
    os.utime(new, ns=(info.st_atime_ns, info.st_mtime_ns))


def _new_target(link: Path, to: str, files, source: Path, copy: Path, at: Path):
    """Where the copied ``link`` has to point, so that it opens the same file.

    A link to a file of the paper opens the copy's file; one that leaves the
    paper (a figure made by a script of the project) opens the project's.
    """
    target = Path(os.path.normpath(link.parent / to))
    for base in (source, files.workspace):
        if target.is_relative_to(base):
            return os.path.relpath(copy / target.relative_to(base), at.parent)
    return target


def _shown(files: WorkspaceFiles, copy: Path, path: Path) -> tuple[Path, str]:
    """``(folder, name below it)`` of what ``path`` of the copy really is.

    It is a part of the copy, or something the paper may use; ``AccessError``
    says that it is neither.
    """
    real, home = Path(os.path.realpath(path)), Path(os.path.realpath(copy))
    if real.is_relative_to(home):
        return home, real.relative_to(home).as_posix()
    return files.place(real)


def own_folder(files: WorkspaceFiles, copy: Path, folder: Path) -> None:
    """Make ``folder`` a real folder of the copy.

    One that was a link becomes a folder of links to what the link showed:
    a text laid into it must not end up in the person's own folder.
    """
    if not folder.is_symlink():
        if folder.is_file():
            folder.unlink()
        folder.mkdir(exist_ok=True)
        return
    top, below = _shown(files, copy, folder)
    if below == ".":
        raise AccessError("A folder of the paper is a link to all of it", 403)
    with open_folder_below(top, below) as opened:
        names = sorted(os.listdir(opened))
    folder.unlink()
    folder.mkdir()
    for name in names:
        (folder / name).symlink_to(top / below / name)


def own_file(files: WorkspaceFiles, copy: Path, path: Path) -> None:
    """A file of the copy that was a link becomes a file with the same content."""
    if path.is_symlink():
        try:
            data = _shown_bytes(files, copy, path)
        except FileNotFoundError:
            data = None
        path.unlink()
        if data is not None:
            path.write_bytes(data)


def _shown_bytes(files: WorkspaceFiles, copy: Path, path: Path) -> bytes:
    with open_file_below(*_shown(files, copy, path)) as stream:
        return stream.read()


def shown_text(files: WorkspaceFiles, copy: Path, path: Path) -> str:
    """The text of ``path`` of the copy, also where it is a link."""
    return _shown_bytes(files, copy, path).decode("utf-8")


def made_files(
    copy: Path, folder: str, doc_type: str, with_pdf: bool
) -> Iterator[tuple[Path, bytes, int]]:
    """``(path, content, mode)`` of what the build made in the copy.

    Only real files of the copy: a link was not made by the build.
    """
    names = [f"logs/{doc_type}.log"]
    if with_pdf:
        names += sorted(p.name for p in (copy / folder).glob(f"{doc_type}.pdf*"))
        # Beside the PDF only for the supplement; the main text's is in logs/.
        logged = f"logs/{doc_type}.aux"
        there = (copy / folder / logged).is_file()
        names.append(logged if there else f"{doc_type}.aux")
    for name in names:
        try:
            with open_file_below(copy, f"{folder}/{name}") as stream:
                mode = stat.S_IMODE(os.fstat(stream.fileno()).st_mode)
                yield copy / folder / name, stream.read(), mode
        except UNREADABLE:
            continue


def keep_result(files: WorkspaceFiles, name: Path, data: bytes, mode: int) -> None:
    """Put a result at ``name`` of the paper in one step.

    No reader sees half a file, and a link at ``name`` gives way to the file.
    """
    unfinished = f".{name.name}.{uuid.uuid4().hex}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC
    with files.open_folder(name.parent) as folder:
        fd = os.open(unfinished, flags, 0o600, dir_fd=folder)
        try:
            with os.fdopen(fd, "wb") as out:
                out.write(data)
                os.fchmod(out.fileno(), mode & 0o777)
            os.replace(unfinished, name.name, src_dir_fd=folder, dst_dir_fd=folder)
        except BaseException:
            os.unlink(unfinished, dir_fd=folder)
            raise


# EOF
