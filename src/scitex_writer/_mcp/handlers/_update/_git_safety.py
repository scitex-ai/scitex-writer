#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_update/_git_safety.py

"""Git safety checks for the update handler."""

import os
import subprocess
from pathlib import Path
from typing import Optional

from ...._utils._git_run import run_git


def is_git_repo(directory: Path) -> bool:
    """Return True if directory is inside a git repository."""
    try:
        result = run_git(
            ["rev-parse", "--is-inside-work-tree"],
            directory,
            capture_output=True,
            text=True,
            timeout=5,
        )
        return result.returncode == 0
    except (subprocess.SubprocessError, FileNotFoundError):
        return False


def has_uncommitted_changes(directory: Path) -> bool:
    """Return True if git working tree has uncommitted changes."""
    try:
        result = run_git(
            ["status", "--porcelain"],
            directory,
            capture_output=True,
            text=True,
            timeout=10,
        )
        return bool(result.stdout.strip())
    except (subprocess.SubprocessError, FileNotFoundError):
        return False


def committed_unmodified(directory: Path, paths: list[Path]) -> set[Path]:
    """The subset of ``paths`` that git can restore exactly as they are now.

    A path qualifies when it is tracked and identical to ``HEAD`` in both the
    index and the working tree, so deleting it loses nothing a
    ``git checkout`` cannot bring back. Untracked, staged, modified, or
    unreadable-by-git paths never qualify; any git failure (no repository, no
    commit yet) yields the empty set.
    """
    if not paths:
        return set()
    rels = [os.path.relpath(p, directory) for p in paths]

    def _z(args: list[str]) -> Optional[set[str]]:
        try:
            result = run_git(
                [*args, "-z", "--", *rels],
                directory,
                capture_output=True,
                text=True,
                timeout=30,
            )
        except (subprocess.SubprocessError, FileNotFoundError):
            return None
        if result.returncode != 0:
            return None
        return {r for r in result.stdout.split("\0") if r}

    tracked = _z(["ls-files"])
    changed = _z(["diff", "--name-only", "--relative", "HEAD"])
    if tracked is None or changed is None:
        return set()
    return {
        p
        for p, rel in zip(paths, rels)
        if Path(rel).as_posix() in tracked and Path(rel).as_posix() not in changed
    }


def git_status_summary(directory: Path) -> str:
    """Return a short git status summary for error messages."""
    try:
        result = run_git(
            ["status", "--short"],
            directory,
            capture_output=True,
            text=True,
            timeout=10,
        )
        lines = result.stdout.strip().splitlines()
        if len(lines) > 5:
            return "\n".join(lines[:5]) + f"\n  ... and {len(lines) - 5} more"
        return result.stdout.strip()
    except Exception:
        return "(could not read git status)"


# EOF
