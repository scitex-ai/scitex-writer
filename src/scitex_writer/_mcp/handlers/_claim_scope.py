#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_claim_scope.py

"""Which clew claims belong to THIS manuscript: scope + repo-relative path.

Before this module, writer found its claims by ABSOLUTE path prefix
(``list_claims(file_path_prefix=<project dir>)``). The clew store keeps the
absolute path each claim was registered from, so any other checkout of the
same repository — a linked ``git worktree``, a moved directory, another
host — found none of them. ``sync`` then "re-imported" every claim from the
derived ``claims.json``, and re-registering resets a claim to ``registered``:
a whole paper's verified claims were silently downgraded by one compile.

Now a claim is looked up by what does not change between checkouts:

* the **clew project scope** (``project_root=``) — clew shares one scope
  across a repository's checkouts and keeps separate repositories apart; and
* the **repo-relative manuscript directory** (``"."``, ``"paper"``,
  ``".scitex/writer"``), recorded in the claim's writer metadata as
  ``manuscript`` on registration. Rows written before that are matched by
  writer's own layout: the stored path ends in
  ``<manuscript>/0X_<doc>/contents/...`` or ``<manuscript>/00_shared/claims.json``.

Each row's own checkout root (``row_root``) is derived the same way, so its
paths can be REBASED onto this checkout for display and for the derived
export — the export is identical whichever checkout writes it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, List, Optional, Tuple

#: Writer-layout tails a claim's manuscript location can end in, below the
#: manuscript directory. Used to find a row's manuscript dir from its path.
_LAYOUT_ANCHORS: Tuple[Tuple[str, ...], ...] = (
    ("01_manuscript", "contents"),
    ("02_supplementary", "contents"),
    ("03_revision", "contents"),
    ("00_shared", "claims.json"),
)

#: The writer-metadata key holding the repo-relative manuscript directory.
MANUSCRIPT_KEY = "manuscript"


def manuscript_rel(project_path: Path, scope_root: Path) -> str:
    """``project_path`` relative to the clew project root, as POSIX ("." if equal).

    A manuscript outside its clew root (which clew's own root rule does not
    produce) falls back to its absolute path, so it never matches another.
    """
    try:
        rel = project_path.resolve().relative_to(scope_root.resolve())
    except ValueError:
        return project_path.resolve().as_posix()
    return rel.as_posix() or "."


def _parts(rel: str) -> Tuple[str, ...]:
    return () if rel == "." else PurePosixPath(rel).parts


def _manuscript_dir_by_layout(file_path: str) -> Optional[Path]:
    """The manuscript directory ``file_path`` lies in, by writer's layout."""
    parts = Path(file_path).parts
    best = None
    for anchor in _LAYOUT_ANCHORS:
        width = len(anchor)
        for i in range(len(parts) - width, 0, -1):
            if parts[i : i + width] == anchor:
                if best is None or i > best:
                    best = i
                break
    return None if best is None else Path(*parts[:best])


def _strip_suffix(directory: Path, suffix: Tuple[str, ...]) -> Optional[Path]:
    """``directory`` without its trailing ``suffix`` parts; None if absent."""
    if not suffix:
        return directory
    if directory.parts[-len(suffix) :] != suffix:
        return None
    return Path(*directory.parts[: -len(suffix)])


@dataclass(frozen=True)
class ScopedRow:
    """A clew claim row of this manuscript, and the checkout it was written in."""

    row: Any
    #: The checkout root the row's paths are under (None: not derivable).
    row_root: Optional[Path]

    def rebased(self, path: Optional[str], root: Path) -> Optional[str]:
        """``path`` moved from the row's checkout onto ``root`` (else unchanged)."""
        if not path or self.row_root is None or self.row_root == root:
            return path
        try:
            return str(root / Path(path).relative_to(self.row_root))
        except ValueError:
            return path


def _row_manuscript(row: Any) -> Optional[str]:
    metadata = getattr(row, "metadata", None)
    if isinstance(metadata, dict):
        value = metadata.get(MANUSCRIPT_KEY)
        return value if isinstance(value, str) else None
    return None


def owned_rows(rows: Iterable[Any], scope_root: Path, rel: str) -> List[ScopedRow]:
    """The rows of the manuscript at ``rel`` in this scope, with their roots.

    A row belongs here when its recorded ``manuscript`` equals ``rel``. A row
    registered before that key existed belongs here when writer's layout puts
    its manuscript directory exactly at this checkout's manuscript directory,
    or — in another checkout — at a directory ending in ``rel``.

    The row's checkout root is its manuscript directory minus ``rel``; for a
    recorded row whose path follows no writer layout (an explicit
    ``tex_file``), it is this checkout when the path lies here, else unknown.
    """
    suffix = _parts(rel)
    here = scope_root.joinpath(*suffix)
    owned: List[ScopedRow] = []
    for row in rows:
        recorded = _row_manuscript(row)
        if recorded is not None and recorded != rel:
            continue
        path = Path(row.file_path or "")
        directory = _manuscript_dir_by_layout(row.file_path or "")
        root = _strip_suffix(directory, suffix) if directory is not None else None
        if recorded is None:
            if directory is None:
                # No writer layout (an explicit tex_file): the old rule — the
                # path lies in this checkout's manuscript directory.
                if path == here or here in path.parents:
                    owned.append(ScopedRow(row, scope_root))
                continue
            if root is None:
                continue
            in_this_checkout = (
                directory == scope_root or scope_root in directory.parents
            )
            if in_this_checkout and directory != here:
                continue  # another manuscript of this checkout
            owned.append(ScopedRow(row, scope_root if in_this_checkout else root))
            continue
        if root is None and (path == here or here in path.parents):
            root = scope_root
        owned.append(ScopedRow(row, root))
    return owned


def moved_checkouts(owned: Iterable[ScopedRow], scope_root: Path) -> List[Path]:
    """Checkout roots this manuscript's rows point at that NO LONGER EXIST.

    Such a checkout was moved (or deleted): its rows are this checkout's to
    adopt. A root that still exists is another live checkout (the main tree
    while building in a linked worktree) and is left alone.
    """
    roots = {
        s.row_root for s in owned if s.row_root is not None and s.row_root != scope_root
    }
    return sorted(r for r in roots if not r.exists())


__all__ = [
    "MANUSCRIPT_KEY",
    "ScopedRow",
    "manuscript_rel",
    "moved_checkouts",
    "owned_rows",
]

# EOF
