#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_safe_write.py

"""Containment and descriptor-relative, no-follow writes inside a project.

Split out of :mod:`scitex_writer.workspace_layout`, which re-exports
:func:`is_inside`. Every write this package performs inside somebody else's
project goes through :func:`_write_under`, so a symlink swapped into a path
after a check can never redirect the write out of the project.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional, Union

PathLike = Union[str, Path]


def is_inside(child: PathLike, parent: PathLike) -> bool:
    """True when ``child`` is ``parent`` or lives under it, AFTER resolution.

    The containment predicate for every write this package performs inside
    somebody else's project. Resolution is the point: a plain textual prefix
    check would accept ``<parent>/../elsewhere`` and a link to anywhere, which
    is exactly the shape that let a symlinked workspace redirect the
    vendored-script refresh out of the project (2026-09-17 review finding).

    Lives here rather than beside its callers because ``workspace_layout`` owns
    what a workspace path MEANS; callers that write use this instead of
    re-deriving it.
    """
    child_path, parent_path = Path(child).resolve(), Path(parent).resolve()
    return child_path == parent_path or parent_path in child_path.parents


def _open_or_make_dir(parent_fd: int, name: str) -> Optional[int]:
    """Open ``name`` under ``parent_fd`` as a directory, creating it if absent.

    ``O_NOFOLLOW`` refuses a symlinked component, and ``dir_fd`` keeps every
    lookup relative to an already-open descriptor — so a path can be swapped for
    a link after any earlier check without redirecting this open. Returns the new
    fd, or ``None`` when the component exists as something other than a real
    directory (a symlink, a file) or cannot be created.
    """
    try:
        return os.open(
            name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd
        )
    except FileNotFoundError:
        pass
    except OSError:
        return None  # ELOOP (a symlink), ENOTDIR, EACCES ...
    try:
        os.mkdir(name, dir_fd=parent_fd)
    except FileExistsError:
        pass  # raced with another writer; the open below decides
    except OSError:
        return None
    try:
        return os.open(
            name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd
        )
    except OSError:
        return None


def _write_under(root: Path, rel_parts: tuple, data: bytes, mode: int = 0o644) -> bool:
    """Write ``root/rel_parts`` with descriptor-relative, no-follow operations.

    THE WRITE BOUNDARY, and the reason this is not a pathname check: a check
    followed by ``shutil.copy2(path)`` is a race — a reviewer swapped an
    already-checked destination parent for an external symlink in that window and
    the copy followed it out of the workspace. Here the walk descends by
    ``dir_fd`` with ``O_NOFOLLOW`` at EVERY component, the payload goes to a
    temporary name through an fd obtained the same way, and the final step is
    ``os.rename`` — which REPLACES whatever entry holds the name and never
    follows it. An fd pins an inode, not a name, so swapping a path after this
    point cannot redirect the write.

    Returns ``True`` only when the file is in place; anything else (a symlinked
    component, a file where a directory belongs, an I/O error) returns ``False``
    and leaves nothing behind — callers treat that as an incomplete refresh.
    """
    try:
        root_fd = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return False

    fd = root_fd
    try:
        for part in rel_parts[:-1]:
            child_fd = _open_or_make_dir(fd, part)
            if child_fd is None:
                return False
            os.close(fd)
            fd = child_fd
        name = rel_parts[-1]
        tmp_name = f".{name}.scitex-tmp"
        try:
            tmp_fd = os.open(
                tmp_name,
                os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW,
                mode,
                dir_fd=fd,
            )
        except OSError:
            return False
        try:
            os.write(tmp_fd, data)
        finally:
            os.close(tmp_fd)
        os.rename(tmp_name, name, src_dir_fd=fd, dst_dir_fd=fd)
        return True
    except OSError:
        return False
    finally:
        os.close(fd)


def _vendored_script_mode(source: Path) -> int:
    """Public engine scripts keep executable entry points after safe copying.

    Shell entry points also work when wheel/archive extraction drops mode bits.
    User/group write permissions and special mode bits are never imported.
    """
    return 0o755 if source.suffix == ".sh" or source.stat().st_mode & 0o111 else 0o644


__all__ = ["is_inside", "_open_or_make_dir", "_write_under", "_vendored_script_mode"]

# EOF
