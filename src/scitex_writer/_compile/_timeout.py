#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_timeout.py

"""The compile timeout, scaled to the manuscript, and the timed-out-but-built case.

A fixed 300 s cap was sized for a small paper. A manuscript with about 900
registered claims spends minutes in the claim steps alone (render, Clew's
re-verification of every claim, anchors, figure claims), hit the cap and was
reported as a FAILED compile although its PDF had been written. So:

* :func:`default_timeout` grows with the number of claims the manuscript
  registers (read from the derived ``00_shared/claims.json``, no store
  access); callers that pass a timeout keep theirs;
* :func:`fresh_pdf` says whether a run that timed out had already written its
  PDF, so the caller reports a warning instead of a failure.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Optional

#: Seconds every compile gets.
BASE_TIMEOUT_SEC = 300
#: Extra seconds per registered claim.
PER_CLAIM_SEC = 0.5

#: Output PDF of each document, relative to the workspace.
PDF_PATHS = {
    "manuscript": "01_manuscript/manuscript.pdf",
    "supplementary": "02_supplementary/supplementary.pdf",
    "revision": "03_revision/revision.pdf",
}


def claim_count(project_dir: Path) -> int:
    """Claims listed in the workspace's derived ``00_shared/claims.json`` (0 if none)."""
    from .._utils._workspace_files import UNREADABLE, WorkspaceFiles

    try:
        text = WorkspaceFiles(project_dir).read_text("00_shared/claims.json")
        claims = json.loads(text).get("claims")
    except (*UNREADABLE, ValueError, AttributeError):
        return 0
    return len(claims) if isinstance(claims, (dict, list)) else 0


def default_timeout(project_dir: Path) -> int:
    """``BASE_TIMEOUT_SEC + PER_CLAIM_SEC x claims`` (300 s for no claims)."""
    return int(BASE_TIMEOUT_SEC + PER_CLAIM_SEC * claim_count(project_dir))


def resolve_timeout(project_dir: Path, timeout: Optional[int]) -> int:
    """The caller's timeout, else :func:`default_timeout`."""
    return int(timeout) if timeout else default_timeout(project_dir)


def fresh_pdf(project_dir: Path, doc_type: str, since: float) -> Optional[Path]:
    """The document's PDF when this run wrote it (modified at or after ``since``)."""
    rel = PDF_PATHS.get(doc_type)
    if rel is None:
        return None
    pdf = Path(project_dir) / rel
    try:
        return pdf if pdf.stat().st_mtime >= since else None
    except OSError:
        return None


def timed_out_warning(timeout: int) -> str:
    return (
        f"The compile reached its {timeout} s timeout after the PDF was written; "
        "the steps after it (claim anchors, figure claims, citation verdicts, "
        "archive) may be incomplete. Pass a larger timeout (--timeout) to let "
        "them finish."
    )


def started_now() -> float:
    """A start time with one second of slack for 1 s-resolution mtimes."""
    return time.time() - 1.0


__all__ = [
    "BASE_TIMEOUT_SEC",
    "PER_CLAIM_SEC",
    "claim_count",
    "default_timeout",
    "fresh_pdf",
    "resolve_timeout",
    "started_now",
    "timed_out_warning",
]

# EOF
