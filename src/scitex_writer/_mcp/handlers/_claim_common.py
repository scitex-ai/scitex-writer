#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_mcp/handlers/_claim_common.py

"""Helpers every claim handler shares: display string, store read, failure."""

from pathlib import Path
from typing import Any, Dict

from ._claim_format import _render_claim
from ._claim_store import ClewUnavailableError, LegacyClaimsError, sync


def _display(entry: Dict[str, Any]) -> str:
    """The display string clew carries for a claim (LaTeX-ready, nature)."""
    return _render_claim(entry, "nature")


def _load_claims(project_path: Path) -> Dict:
    """All claims of the project, read from the Clew store.

    Raises ClewUnavailableError when clew or its store is unavailable — there
    is deliberately no fallback to reading the JSON file directly.
    """
    claims, notices = sync(Path(project_path), _display)
    return {"claims": claims, "notices": notices}


def _failure(exc: Exception) -> Dict:
    kind = "clew_unavailable" if isinstance(exc, ClewUnavailableError) else None
    if isinstance(exc, LegacyClaimsError):
        kind = "legacy_claims"
    out = {"success": False, "error": str(exc)}
    if kind:
        out["error_kind"] = kind
    return out


__all__ = ["_display", "_failure", "_load_claims"]

# EOF
