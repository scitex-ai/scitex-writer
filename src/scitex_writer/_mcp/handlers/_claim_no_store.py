#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_claim_no_store.py

r"""Claims on a host with NO claim store: degrade, never refuse the PDF.

A first compile happens before anyone has set up a claim store: a fresh
project on a laptop without PostgreSQL, a compile sandbox without server
binaries, a host that hands the compile :meth:`ClaimsStore.none`. Refusing
the PDF there blocks the very first thing a researcher does. So the claims
layer degrades instead:

* the render writes ``claims_rendered.tex`` with NO values, so every
  ``\vclaim{id}`` prints ``[claim:<id>]`` -- visible, never a stale number;
* the result says ``store_state: "none"`` and carries a notice ("No claims
  yet." for a project without claims), which is information, not an error.

A store that was NAMED (a host's store, ``SCITEX_STORE_DSN``) and fails is a
different fact: it still raises, with the readable reason the store layer
gives (:mod:`._claim_clew`).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Callable, Dict, Optional

from ..._utils._workspace_files import UNREADABLE, WorkspaceFiles
from ._claim_clew import (
    ClewUnavailableError,
    claims_store_configured,
    host_declared_no_store,
)
from ._claim_render import claims_rendered_tex
from ._claim_store import CLAIMS_FILE

#: ``store_state`` of a render or check on a host with no claim store.
NO_STORE = "none"


def load_unless_no_store(
    project_path: Path, load: Callable[[Path], Dict]
) -> Optional[Dict]:
    """``load(project_path)``, or ``None`` when this host has no claim store.

    "No store" is the host saying so (:meth:`ClaimsStore.none`, or
    ``SCITEX_WRITER_CLAIMS_STORE=unavailable`` in an engine subprocess), or no
    store being named at all (no host store, no ``SCITEX_STORE_DSN``) while
    clew's per-user local default cannot be reached or created. A NAMED store
    that fails re-raises.
    """
    if host_declared_no_store():
        return None
    try:
        return load(project_path)
    except ClewUnavailableError:
        if claims_store_configured():
            raise
        return None


def registered_in_export(project_path: Path) -> int:
    """How many claims the derived export lists (0 when absent or unreadable)."""
    try:
        data = json.loads(WorkspaceFiles(project_path).read_text(CLAIMS_FILE))
        return len(data.get("claims") or {})
    except (*UNREADABLE, ValueError, AttributeError):
        return 0


def no_store_notice(project_path: Path) -> str:
    """What the user is told when there is no store (a notice, not an error)."""
    registered = registered_in_export(project_path)
    if not registered:
        return "No claims yet."
    return (
        f"No claim store on this host, so the {registered} registered claim(s) "
        "print as [claim:<id>] instead of their values. The PDF was built; the "
        "values appear once the project has a claim store."
    )


def render_without_store(project_path: Path, relative: str) -> Dict:
    r"""Write ``claims_rendered.tex`` with no values; return the render result.

    Overwrites any earlier file, so a value rendered while a store was still
    reachable can never ship as if it were current.
    """
    output_path = Path(project_path) / relative
    WorkspaceFiles(project_path).write_text(
        relative,
        claims_rendered_tex({}, "no claim store on this host (no claim values)"),
    )
    return {
        "success": True,
        "rendered_path": str(output_path),
        "claims_count": 0,
        "store": None,
        "store_state": NO_STORE,
        "notices": [no_store_notice(Path(project_path))],
    }


def no_store_check_result(project_path: Path) -> Dict:
    """The claim value check's result when there is no store: nothing to compare."""
    return {
        "success": True,
        "ok": True,
        "checked": [],
        "mismatches": [],
        "unlocated": [],
        "store_state": NO_STORE,
        "notices": [no_store_notice(Path(project_path))],
    }


__all__ = [
    "NO_STORE",
    "load_unless_no_store",
    "no_store_check_result",
    "no_store_notice",
    "registered_in_export",
    "render_without_store",
]

# EOF
