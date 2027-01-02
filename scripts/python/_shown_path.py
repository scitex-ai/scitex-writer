#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_shown_path.py

"""A path as the flattened .tex may name it: never the checkout's absolute path.

The flattened manuscript.tex / supplementary.tex is tracked by most projects.
An absolute path in it (even in a comment) names whichever checkout compiled
last -- a home directory, a scratch disk, an agent worktree -- so the file
changes with the checkout and leaks where the authors keep their files.
"""

from pathlib import Path


def shown_path(path, *, compile_dir=None) -> str:
    """``path`` relative to the working directory (the project root the
    compile runs from), ``./``-prefixed, when it lies inside it; otherwise as
    given (a file outside the project has no portable name)."""
    p = Path(path)
    if not p.is_absolute():
        return str(path)
    try:
        return "./" + p.relative_to((compile_dir or Path.cwd()).resolve()).as_posix()
    except ValueError:
        return str(path)


# EOF
