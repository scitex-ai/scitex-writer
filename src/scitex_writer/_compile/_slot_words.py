#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_slot_words.py

"""What a person reads when a compile place is the reason there is no PDF.

``reason -> (title, next step)``, merged into the one table of
``_diagnostics/_outcome.py``. The editor has the same reasons in Japanese
(``_django/frontend/src/compile-place.ts``); a test keeps the two lists equal.
"""

from __future__ import annotations

SERVER_BUSY = "server-busy"
PLACE_DOWN = "compile-place-down"
PLACE_LOST = "compile-place-lost"
TOO_LARGE = "project-too-large"
LINK_OUTSIDE = "link-outside-project"
NOT_IN_A_PLACE = "not-in-a-compile-place"

SLOT_EXPLANATIONS = {
    SERVER_BUSY: (
        "Many people are making PDFs right now",
        "Your turn did not come in time. Your text is fine and unchanged; "
        "try again in a minute",
    ),
    PLACE_DOWN: (
        "PDFs cannot be made at the moment",
        "This is our fault, not your text's. Your files are unchanged; try again "
        "in a few minutes, and contact support if it persists",
    ),
    PLACE_LOST: (
        "Making the PDF was interrupted on our server",
        "This is our fault, not your text's. Your files are unchanged; try again",
    ),
    TOO_LARGE: (
        "The project is too large to make a PDF here",
        "Remove large files the paper does not use from the manuscript folders, "
        "then try again",
    ),
    LINK_OUTSIDE: (
        "A link in the project leads out of it",
        "Put a copy of the file itself in the place of the link named in the "
        "detail, then try again",
    ),
    NOT_IN_A_PLACE: (
        "This is not available on this server",
        "Comparing versions, archiving and exporting work on the project's "
        "history or outside the place where PDFs are made. The PDF of your paper "
        "is not affected",
    ),
}


def not_in_a_place(what: str) -> dict:
    """The refusal of something only this process could do, as a result dict."""
    from ._diagnostics import diagnose_exception

    title, hint = SLOT_EXPLANATIONS[NOT_IN_A_PLACE]
    error = f"{title}: {what}. {hint}."
    return {
        "success": False,
        "reason": NOT_IN_A_PLACE,
        "error": error,
        "diagnostics": diagnose_exception(error, hint=hint),
    }


__all__ = [
    "LINK_OUTSIDE",
    "NOT_IN_A_PLACE",
    "PLACE_DOWN",
    "PLACE_LOST",
    "SERVER_BUSY",
    "SLOT_EXPLANATIONS",
    "TOO_LARGE",
    "not_in_a_place",
]

# EOF
