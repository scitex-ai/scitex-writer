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
     "detail": "RuntimeError: ...",
     "server_side": false}

``server_side`` is true when the server failed and the author's text did not.
"""

from __future__ import annotations

from typing import Mapping, Optional

from .._slot_words import PLACE_DOWN, PLACE_LOST, SLOT_EXPLANATIONS
from .._turned_off import TURNED_OFF, says_turned_off
from ._model import (
    CHECK_FAILED,
    DISK_FULL,
    ENGINE_FAILED,
    INPUT_REFUSED,
    LETTERS_NOT_IN_TEMPLATE,
    LETTERS_NOT_INSTALLED,
)
from ._server_side import INPUT_REFUSED_HINT, TEMPLATE_HINT

#: Attribute a pre-engine step sets on the exception it re-raises, naming the
#: refusal reason it already recorded. Callers read it with ``getattr`` so the
#: exception type and message stay exactly what the lower layer raised.
REFUSAL_REASON_ATTR = "compile_refusal_reason"

LATEX_ERROR = "latex-error"
UNKNOWN_REASON = "unknown"

_OUR_FAULT = "We could not make the PDF. This is our fault, not yours"
_SERVER_SIDE = (
    "Your text is not the cause, and it is saved. You do not need to change "
    "anything. Please try again in a few minutes. If it happens again, send us "
    "the details below"
)

#: Failures of the server. The page says so and does not send the author to
#: look for an error in the text.
SERVER_SIDE_REASONS = frozenset(
    {
        ENGINE_FAILED,
        DISK_FULL,
        LETTERS_NOT_INSTALLED,
        PLACE_DOWN,
        PLACE_LOST,
        "engine-not-found",
        "engine-nonzero",
        "promoted-without-pdf",
        "exit-zero-no-pdf",
        "exception",
        "version-stamp-failed",
    }
)

#: Reasons that only say "no PDF": what the logs hold decides between the
#: author's text and the server.
_ENGINE_ENDED = (None, "engine-nonzero", "promoted-without-pdf", "exit-zero-no-pdf")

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
    "claims-in-old-file": (
        "The numbers of this paper are kept in an older file",
        "Waiting does not help. Run `scitex-writer claims migrate -p <your paper>` "
        "once in a terminal, then make the PDF again. Your text is not changed, and "
        "the older file is kept beside the new one",
    ),
    "version-stamp-failed": (
        _OUR_FAULT,
        _SERVER_SIDE,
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
    # The three below are what is left when the logs name no error of the text.
    "engine-nonzero": (_OUR_FAULT, _SERVER_SIDE),
    "promoted-without-pdf": (_OUR_FAULT, _SERVER_SIDE),
    "exit-zero-no-pdf": (_OUR_FAULT, _SERVER_SIDE),
    ENGINE_FAILED: (_OUR_FAULT, _SERVER_SIDE),
    DISK_FULL: (
        "We could not make the PDF: our server is full. This is our fault, not yours",
        _SERVER_SIDE,
    ),
    CHECK_FAILED: (
        "A check of the paper stopped the PDF",
        "Your text is saved. The line below says what was found: correct it, "
        "then make the PDF again",
    ),
    LETTERS_NOT_INSTALLED: (
        "Japanese, Chinese or Korean packages are missing on this server",
        "Your text is not the cause, and it is saved. No PDF was made, because "
        "it would lack these letters. Please tell us, so that we install them",
    ),
    LETTERS_NOT_IN_TEMPLATE: (
        "This template cannot print Japanese, Chinese or Korean letters",
        TEMPLATE_HINT,
    ),
    INPUT_REFUSED: (
        "The text uses a file outside this project",
        INPUT_REFUSED_HINT,
    ),
    "timeout": (
        "The compile took too long and was stopped",
        "Look for a macro or figure that never finishes, or use Draft mode to "
        "compile only the current section",
    ),
    "engine-not-found": (_OUR_FAULT, _SERVER_SIDE),
    "exception": (_OUR_FAULT, _SERVER_SIDE),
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
    if reason in _ENGINE_ENDED and causes:
        reason = _reason_in_the_logs(causes, reason)
    return reason or UNKNOWN_REASON


def _reason_in_the_logs(causes: set, reason: Optional[str]) -> Optional[str]:
    """Whose failure the error diagnostics of a finished engine run name."""
    if DISK_FULL in causes:
        return DISK_FULL
    for named in (LETTERS_NOT_INSTALLED, LETTERS_NOT_IN_TEMPLATE):
        if named in causes:
            return named
    for only in (INPUT_REFUSED, "engine-not-found", ENGINE_FAILED, CHECK_FAILED):
        if causes == {only}:
            return only
    if causes == {UNKNOWN_REASON} and reason is None:
        return None
    # LaTeX ran and named an error; it may be one no rule knows.
    return LATEX_ERROR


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
        "server_side": reason in SERVER_SIDE_REASONS,
    }


__all__ = [
    "LATEX_ERROR",
    "REASON_EXPLANATIONS",
    "REFUSAL_REASON_ATTR",
    "SERVER_SIDE_REASONS",
    "UNKNOWN_REASON",
    "explain_failure",
    "explain_reason",
    "failure_reason",
]

# EOF
