#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_diagnostics/_outcome.py

"""Why a compile produced no PDF, in words a researcher can act on.

The event log (:mod:`scitex_writer._compile._event_log`) records a machine
``reason`` for every refusal and failure. A user looking at a red status lamp
needs the same fact as a sentence plus a next step, and an editor needs it in
the compile-status payload rather than only in a server log. This module is
the ONE place that maps a reason to that sentence, so the Django status
endpoint, the MCP result and any other front end say the same thing.

Wire form (JSON)::

    {"reason": "claims-render-failed",
     "title": "Claims could not be rendered",
     "next_step": "...",
     "detail": "RuntimeError: ..."}
"""

from __future__ import annotations

from typing import Mapping, Optional

from .._slot_words import SLOT_EXPLANATIONS
from .._turned_off import TURNED_OFF, says_turned_off

#: Attribute a pre-engine step sets on the exception it re-raises, naming the
#: refusal reason it already recorded. Callers read it with ``getattr`` so the
#: exception type and message stay exactly what the lower layer raised.
REFUSAL_REASON_ATTR = "compile_refusal_reason"

LATEX_ERROR = "latex-error"
UNKNOWN_REASON = "unknown"

_SERVER_SIDE = (
    "This is a problem on the compile server, not in your manuscript: try "
    "again in a few minutes, and contact support if it persists"
)

#: reason -> (title, next step). Keys are the event-log vocabulary
#: (REFUSAL_REASONS | FAILURE_REASONS) plus ``latex-error``, the user-facing
#: name for an engine run whose log holds LaTeX errors.
REASON_EXPLANATIONS: Mapping[str, tuple[str, str]] = {
    "claims-render-failed": (
        "Claims could not be rendered",
        "The values behind your \\vclaim macros could not be read, so the "
        "compile stopped instead of printing stale numbers. If the detail "
        "says the claim store is unreachable, the problem is on the server: "
        "try again in a few minutes and contact support if it persists. "
        "Otherwise fix 00_shared/claims.json",
    ),
    "version-stamp-failed": (
        "The provenance stamp could not be written",
        "Check that the project directory is writable, then compile again",
    ),
    "workspace-missing": (
        "This project has no writer workspace",
        "Open the project from the hub so its manuscript workspace is created, "
        "or create it with scitex_writer.ensure_workspace()",
    ),
    "validation": (
        "The manuscript structure is incomplete",
        "Restore the missing manuscript files named in the log, then compile again",
    ),
    "bad-request": (
        "Unknown document type",
        "Choose Manuscript, Supplementary or Revision and compile again",
    ),
    "unknown-doc-type": (
        "Unknown document type",
        "Choose Manuscript, Supplementary or Revision and compile again",
    ),
    TURNED_OFF: (
        "Compiling is turned off on this server for now",
        "Your files are unchanged, and you can go on writing",
    ),
    "busy": (
        "A compile is already running",
        "Wait for the running compile to finish, then compile again",
    ),
    "method-not-allowed": (
        "The compile request was malformed",
        "Reload the page and compile again",
    ),
    LATEX_ERROR: (
        "LaTeX reported errors",
        "Fix the first error listed in the log (click its file:line to jump "
        "there), then compile again",
    ),
    "engine-nonzero": (
        "LaTeX reported errors",
        "Fix the first error listed in the log (click its file:line to jump "
        "there), then compile again",
    ),
    "promoted-without-pdf": (
        "The compile finished but produced no PDF",
        "Open the full log and read the lines just above the first error",
    ),
    "exit-zero-no-pdf": (
        "The compile finished but produced no PDF",
        "Open the full log and read the lines just above the first error",
    ),
    "timeout": (
        "The compile took too long and was stopped",
        "Look for a macro or figure that never finishes, or use Draft mode to "
        "compile only the current section",
    ),
    "engine-not-found": (
        "The LaTeX engine is not installed on the compile server",
        _SERVER_SIDE,
    ),
    "exception": (
        "The compile stopped with an internal error",
        _SERVER_SIDE + "; the log shows the error",
    ),
    **SLOT_EXPLANATIONS,
    UNKNOWN_REASON: (
        "The compile failed",
        'Open the full log ("Show full log") and read the lines just above the '
        "first error",
    ),
}


def explain_reason(reason: Optional[str]) -> tuple[str, str]:
    """Return ``(title, next_step)`` for a reason; unknown reasons get a generic pair."""
    return REASON_EXPLANATIONS.get(reason or "", REASON_EXPLANATIONS[UNKNOWN_REASON])


def failure_reason(result: Optional[Mapping]) -> Optional[str]:
    """The reason a compile ``result`` dict failed, or ``None`` if it succeeded.

    Prefers the ``reason`` the compile layer wrote; falls back to what the
    result's diagnostics say (a timeout status, LaTeX error items) for results
    produced before that field existed.
    """
    if not isinstance(result, Mapping) or result.get("success"):
        return None
    reason = result.get("reason")
    if reason in (None, "engine-nonzero") and says_turned_off(result.get("stderr")):
        return TURNED_OFF
    if result.get("error_kind") == "claims_store_unavailable":
        reason = reason or "claims-render-failed"
    diagnostics = result.get("diagnostics") or {}
    status = diagnostics.get("status") or {}
    if not reason and status.get("code") == "ETIMEDOUT":
        reason = "timeout"
    items = diagnostics.get("items") or []
    causes = {item.get("cause") for item in items if item.get("severity") == "error"}
    if reason in (None, "engine-nonzero") and causes - {UNKNOWN_REASON}:
        # The engine ran and the log names real LaTeX problems.
        reason = "engine-not-found" if causes == {"engine-not-found"} else LATEX_ERROR
    return reason or UNKNOWN_REASON


def explain_failure(result: Optional[Mapping]) -> Optional[dict]:
    """The user-facing failure record for a compile ``result``, or ``None`` on success."""
    reason = failure_reason(result)
    if reason is None:
        return None
    title, next_step = explain_reason(reason)
    return {
        "reason": reason,
        "title": title,
        "next_step": next_step,
        "detail": str(result.get("error") or ""),
    }


__all__ = [
    "LATEX_ERROR",
    "REASON_EXPLANATIONS",
    "REFUSAL_REASON_ATTR",
    "UNKNOWN_REASON",
    "explain_failure",
    "explain_reason",
    "failure_reason",
]

# EOF
