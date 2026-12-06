#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_project/_vendored_engine.py

"""The one-time migration for workspaces created before 2.49.

Those workspaces carry a copy of the compile engine (``compile.sh``,
``scripts/``, ``config/load_config.sh``). The engine now runs from the
installed package, so the copies only mislead. This module finds them, tells
a pristine engine copy from anything else, and removes them. Public API is
re-exported by :mod:`scitex_writer.workspace_layout`; import it from there.
"""

from __future__ import annotations

from pathlib import Path
from typing import Iterable, Optional, Union

from .._utils._safe_write import is_inside
from ..workspace_layout import (
    _SCRIPTS_SENTINEL,
    _VENDOR_STAMP_RELPATH,
    EngineNotFoundError,
    engine_root,
    package_scripts_dir,
)

PathLike = Union[str, Path]


def vendored_engine_paths(workspace: PathLike) -> list[Path]:
    """Engine copies a workspace created before 2.49 still carries.

    ``compile.sh``, ``config/load_config.sh``, the retired vendor stamp and
    refresh marker, and
    every file under ``scripts/`` whose path the installed engine also owns,
    plus everything under ``scripts/shell`` and ``scripts/python`` (wholly
    engine; older releases shipped files that have since been retired). A file
    the author added elsewhere under ``scripts/`` is NOT listed.
    """
    ws = Path(workspace)
    found: list[Path] = []
    for rel in (
        Path("compile.sh"),
        Path("config") / "load_config.sh",
        _VENDOR_STAMP_RELPATH,
    ):
        if (ws / rel).is_file() or (ws / rel).is_symlink():
            found.append(ws / rel)
    ws_scripts = ws / "scripts"
    if not ws_scripts.is_dir() or ws_scripts.is_symlink():
        return found
    engine_scripts = package_scripts_dir()
    wholly_engine = ("shell", "python")
    for path in sorted(ws_scripts.rglob("*")):
        if path.is_dir() and not path.is_symlink():
            continue
        rel = path.relative_to(ws_scripts)
        if (
            rel.name == _SCRIPTS_SENTINEL
            or rel.parts[0] in wholly_engine
            or (engine_scripts is not None and (engine_scripts / rel).exists())
        ):
            found.append(path)
    return found


def is_pristine_engine_copy(workspace: PathLike, path: PathLike) -> bool:
    """Is ``path`` provably an unmodified engine copy?

    True for the retired vendor stamp and refresh marker (files only writer
    itself ever wrote), and for a regular file whose bytes equal the installed
    engine's file at the same workspace-relative path. Anything else -- a
    symlink, an edited copy, a file from an older release that no longer
    matches, or a file the author put there -- is NOT provably engine-owned,
    and a caller must not delete it without another way to recover it.
    """
    ws = Path(workspace)
    p = Path(path)
    try:
        rel = p.relative_to(ws)
    except ValueError:
        return False
    if p.is_symlink() or not p.is_file():
        return False
    if rel == _VENDOR_STAMP_RELPATH or rel.name == _SCRIPTS_SENTINEL:
        return True
    try:
        counterpart = engine_root() / rel
    except EngineNotFoundError:
        return False
    if counterpart.is_symlink() or not counterpart.is_file():
        return False
    try:
        return p.read_bytes() == counterpart.read_bytes()
    except OSError:
        return False


def prune_vendored_engine(
    workspace: PathLike,
    dry_run: bool = False,
    only: Optional[Iterable[PathLike]] = None,
) -> list[Path]:
    """Remove the vendored engine copies from a workspace; return what went.

    The one-time migration for projects created before the package became the
    engine. Compiles ignore these copies either way; removing them makes the
    project say what it is. Only paths from :func:`vendored_engine_paths` are
    removed -- restricted further to ``only`` when given -- each re-checked to
    resolve inside the workspace, then any directory under ``scripts/`` left
    empty. Refuses a workspace reached through a symlink, and the engine root
    itself (the scitex-writer repository is a workspace too).

    ``only`` is how a caller that cannot vouch for every listed path (an
    existing author workspace, see ``update-project``) removes just the ones it
    has proven are engine copies; a path in ``only`` that
    :func:`vendored_engine_paths` does not list is ignored.
    """
    ws = Path(workspace)
    if ws.is_symlink():
        raise ValueError(f"refusing to prune through a symlinked workspace: {ws}")
    try:
        if ws.resolve() == engine_root().resolve():
            raise ValueError(f"refusing to prune the engine itself: {ws}")
    except EngineNotFoundError:
        pass
    targets = [p for p in vendored_engine_paths(ws) if is_inside(p.parent, ws)]
    if only is not None:
        allowed = {Path(p) for p in only}
        targets = [p for p in targets if p in allowed]
    if dry_run:
        return targets
    removed: list[Path] = []
    for path in targets:
        try:
            path.unlink()
            removed.append(path)
        except FileNotFoundError:
            continue
    ws_scripts = ws / "scripts"
    if ws_scripts.is_dir() and not ws_scripts.is_symlink():
        for directory in sorted(
            (d for d in ws_scripts.rglob("*") if d.is_dir() and not d.is_symlink()),
            key=lambda d: len(d.parts),
            reverse=True,
        ):
            if not any(directory.iterdir()):
                directory.rmdir()
        if not any(ws_scripts.iterdir()):
            ws_scripts.rmdir()
    return removed


# EOF
