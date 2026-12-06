#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_failure_summary.py

"""The first reasons a compile failed, as short lines a person can act on.

A failed compile used to come back as ``Compilation failed with exit code 1``
with ``errors: null`` and ``stderr_tail: null``: the engine writes its log to
STDOUT (``ERRO:`` / ``[FAIL]`` / ``PROVENANCE-FAIL`` lines) and the LaTeX
errors live in ``<doc>/logs/<doc>.log``, and neither reached the result, the
event log, or the terminal (dog-food 2026-12-06: a titlesec error stopped
latexmk before bibtex and nothing said so).
"""

from __future__ import annotations

import re
from typing import Iterable, Optional

#: Engine output lines that name a failure (after ANSI codes are stripped).
_FAILURE_LINE = re.compile(r"(\[FAIL\]|^\s*ERRO:?|PROVENANCE-FAIL|^\s*✗)")
_ANSI = re.compile(r"\x1b\[[0-9;]*m")

#: How many lines a summary carries (first ones first: the earliest is the cause).
MAX_LINES = 8


def engine_failure_lines(output: Optional[str], limit: int = MAX_LINES) -> list[str]:
    """The engine's own failure lines from its stdout/stderr, in order."""
    found: list[str] = []
    for raw in (output or "").splitlines():
        line = _ANSI.sub("", raw).strip()
        if line and _FAILURE_LINE.search(line) and line not in found:
            found.append(line)
            if len(found) >= limit:
                break
    return found


def diagnostic_error_lines(diagnostics: Optional[dict], limit: int = 3) -> list[str]:
    """Error-severity LaTeX diagnostics as ``file:line: message`` lines."""
    items: Iterable[dict] = (diagnostics or {}).get("items") or []
    lines: list[str] = []
    for item in items:
        if item.get("severity") != "error":
            continue
        where = item.get("file") or ""
        if where and item.get("line"):
            where = f"{where}:{item['line']}"
        message = (item.get("message") or "").strip()
        lines.append(f"{where}: {message}" if where else message)
        if len(lines) >= limit:
            break
    return lines


def failure_summary(
    stdout: Optional[str], stderr: Optional[str], diagnostics: Optional[dict]
) -> list[str]:
    """LaTeX errors first (they are usually the cause), then the engine's lines."""
    lines = diagnostic_error_lines(diagnostics)
    for line in engine_failure_lines(f"{stderr or ''}\n{stdout or ''}"):
        if line not in lines:
            lines.append(line)
    return lines[:MAX_LINES]


__all__ = [
    "MAX_LINES",
    "diagnostic_error_lines",
    "engine_failure_lines",
    "failure_summary",
]

# EOF
