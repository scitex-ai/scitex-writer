#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_missing_parts.py

"""Refuse a compile that this machine cannot do, before it starts.

Only for letters (Japanese, Chinese, Korean) the paper really uses: without
their parts the PDF would lack them. A machine without any LaTeX is refused by
the engine, which knows more ways to find one. Where the engine stays out of
this process nothing is looked up here: the compile place has its own programs,
and this process may not even have the right to run them.
"""

from __future__ import annotations

from scitex_logging import getLogger

from .._core._system_check import LETTERS, missing_for_paper, missing_parts
from ._turned_off import engine_stays_out

LETTERS_NOT_INSTALLED = "letters-not-installed"
#: Exit code of the refusal (EX_UNAVAILABLE of sysexits.h).
EXIT_PARTS_MISSING = 69

logger = getLogger(__name__)


def _sentence(parts) -> str | None:
    return next((part.message for part in parts if part.key == LETTERS), None)


def missing_parts_answer(project_dir, doc_type) -> dict | None:
    """The refusal the project-level compile functions return, or ``None``."""
    from .._dataclasses.config import DOC_TYPE_DIRS
    from ._diagnostics import diagnose_exception, explain_reason
    from ._event_log import EVENT_REFUSAL, record_event

    if doc_type not in DOC_TYPE_DIRS or engine_stays_out():
        return None
    sentence = _sentence(missing_for_paper(project_dir, doc_type))
    if sentence is None:
        return None
    logger.error("Compile refused: %s", sentence)
    record_event(
        project_dir,
        EVENT_REFUSAL,
        reason=LETTERS_NOT_INSTALLED,
        doc_type=doc_type,
        entry_point="mcp",
        detail=sentence,
    )
    return {
        "success": False,
        "reason": LETTERS_NOT_INSTALLED,
        "exit_code": EXIT_PARTS_MISSING,
        "error": sentence,
        "stderr": f"ERROR: {sentence}",
        "diagnostics": diagnose_exception(
            sentence,
            cause=LETTERS_NOT_INSTALLED,
            hint=explain_reason(LETTERS_NOT_INSTALLED)[1],
        ),
    }


def missing_parts_result(text=None, *, project_dir=None, doc_type=None, **fields):
    """The refusal as a ``CompilationResult``, or ``None``."""
    from .._dataclasses import CompilationResult

    if project_dir is not None:
        answer = missing_parts_answer(project_dir, doc_type)
        sentence = answer and answer["error"]
    elif engine_stays_out():
        return None
    else:
        sentence = _sentence(missing_parts(text or ""))
    if not sentence:
        return None
    return CompilationResult(
        success=False,
        exit_code=EXIT_PARTS_MISSING,
        stdout="",
        stderr=f"ERROR: {sentence}",
        message=sentence,
        **fields,
    )


__all__ = ["EXIT_PARTS_MISSING", "missing_parts_answer", "missing_parts_result"]

# EOF
