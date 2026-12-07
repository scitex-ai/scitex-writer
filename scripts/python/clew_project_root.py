#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/clew_project_root.py

"""Print the clew project root that owns a writer workspace.

A project made by ``create-project`` keeps its manuscript in a WORKSPACE,
``<project>/.scitex/writer``. With the default ``child`` git strategy that
workspace is its own git repository, so a clew command started inside it
resolves the workspace as "the project" and finds none of the claims the
author registered at ``<project>``: the Provenance marks box said 0 claims and
was not drawn. Only the ``parent`` strategy worked, because there the git root
is ``<project>`` again.

This answers the question with clew's own rule, started where the author
works: at ``<project>`` for the workspace layout, at the workspace itself for
a standalone writer project. It is the same rule the writer's claim handlers
use (``scitex_writer._mcp.handlers._claim_clew._clew_root``). The compile
exports the answer as ``SCITEX_SESSION_PROJECT_ROOT`` -- the variable clew and
scitex-session both read for an explicit root -- so every clew step of one
compile (export-tex, export-claims, verify, figure claims) sees one project,
whatever the git strategy.

Without scitex-clew (it is optional) the start directory is printed.

Usage: clew_project_root.py <workspace>
"""

from __future__ import annotations

import sys
from pathlib import Path

_WORKSPACE_PARTS = (".scitex", "writer")


def clew_start(workspace: Path) -> Path:
    """Where clew's root search starts for ``workspace``.

    ``<project>`` for a ``<project>/.scitex/writer`` workspace, else the
    workspace itself.

    Examples
    --------
    >>> clew_start(Path("/p/.scitex/writer")).as_posix()
    '/p'
    >>> clew_start(Path("/p/paper")).as_posix()
    '/p/paper'
    """
    if workspace.parts[-2:] == _WORKSPACE_PARTS:
        return workspace.parent.parent
    return workspace


def resolve_clew_root(workspace) -> Path:
    """The clew project root owning ``workspace`` (see module docstring)."""
    start = clew_start(Path(workspace).resolve())
    try:
        import scitex_clew

        return Path(scitex_clew.project_root_info(start=start)["project_root"])
    except Exception:  # clew absent, too old, or its rule refused the start
        return start


def main(argv) -> int:
    workspace = argv[1] if len(argv) > 1 else "."
    print(resolve_clew_root(workspace))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

# EOF
