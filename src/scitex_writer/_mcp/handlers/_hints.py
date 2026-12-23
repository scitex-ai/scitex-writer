#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Read the manuscript-hints feed sidecar (.scitex/writer/hints.json).

The feed is PRODUCED at compile time by ``scripts/python/manuscript_hints.py``
(the "Manuscript Hints" compile stage) — the data layer of the dynamic-paper
UI. This reader just SERVES it to the editor's Details pane. Framework-agnostic
(the Django / MCP / Flask surfaces are all thin wrappers around this).
"""

from __future__ import annotations

import copy
import json

from ..._utils._workspace_files import UNREADABLE, WorkspaceFiles

HINTS_JSON = ".scitex/writer/hints.json"

_EMPTY_FEED = {
    "schema": "manuscript-hints/1",
    "summary": {"total": 0, "by_severity": {}, "by_kind": {}},
    "hints": [],
}


def get_hints(project_dir: str) -> dict:
    """The manuscript-hints feed for ``project_dir``.

    Returns an EMPTY feed (never raises) when the sidecar is absent, unreadable,
    or malformed — the UI treats "no feed yet" (paper not compiled since the
    feature landed) the same as "no hints". A deep copy is returned so callers
    cannot mutate the module-level default.
    """
    try:
        data = json.loads(WorkspaceFiles(project_dir).read_text(HINTS_JSON))
    except (*UNREADABLE, json.JSONDecodeError):
        return copy.deepcopy(_EMPTY_FEED)
    if not isinstance(data, dict) or not isinstance(data.get("hints"), list):
        return copy.deepcopy(_EMPTY_FEED)
    return data


__all__ = ["get_hints", "HINTS_JSON"]
