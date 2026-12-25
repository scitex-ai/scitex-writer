#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_diagnostics/_server_side.py

"""Tell a compile the SERVER failed from one the author's text failed.

An author can act on a LaTeX error and on nothing else. A script that may not
run, a missing program, a full disk or a container that does not start is the
site's fault, and the page must say so. This module decides from what the
engine and LaTeX wrote, never from the exit code alone:

* a full disk is the cause of whatever error follows it, so it always counts;
* any other message counts only when the logs hold no error of the text;
* a compile that failed without naming any error is the engine's too: the
  steps that check the author's work say what they found.
"""

from __future__ import annotations

import re

from ._model import (
    CHECK_FAILED,
    DISK_FULL,
    ENGINE_FAILED,
    INPUT_REFUSED,
    LETTERS_NOT_IN_TEMPLATE,
    LETTERS_NOT_INSTALLED,
    SEVERITY_ERROR,
    LatexDiagnostic,
)

#: Shown under the details of a failure that is the server's.
SERVER_SIDE_HINT = (
    "This is a problem on the server, not in the text. The full log "
    '("Show full log") has the details for support'
)
DISK_FULL_HINT = "The server has no free space: free some, then compile again"
CHECK_FAILED_HINT = "The line above and the full log say what was found"
INPUT_REFUSED_HINT = (
    "Put the file into the project and name it by its path inside the project"
)

TEMPLATE_HINT = (
    "Choose a template that also works with XeLaTeX, or write these words in "
    "Latin letters. No PDF was made, because it would lack them"
)

_DISK_FULL = re.compile(
    r"No space left on device|Disk quota exceeded|I can't write on file"
)

#: Messages of the shell, the kernel and the container runtime.
_ENGINE_BROKEN = re.compile(
    r"\.(?:sh|src|py): (?:line \d+: )?.*?"
    r"(?:Permission denied|No such file or directory|cannot execute)"
    r"|line \d+: \S+: (?:command not found|Permission denied|No such file or directory)"
    r"|can't open file '[^']+\.py'"
    r"|/bin/bash: .+: (?:No such file or directory|Permission denied)"
    r"|fuse: device not found|failed to mount|while (?:loading|running) container"
    r"|FATAL: +\S.*(?:container|image|\.sif)"
    r"|Cannot connect to the Docker daemon"
    r"|Cannot allocate memory|Out of memory|ModuleNotFoundError"
    r"|Excel table .+ is not installed\."
    r"|not installed completely|Missing required tools|No LaTeX installation found|latexmk not available"
    r"|^(?:.*: line \d+: +\d+ )?Killed\b"
)

#: Steps that look at the author's work and stop the compile.
_CHECK_STOPPED = re.compile(
    r"Compile verification failed|Overflow check failed|Asset processing failed"
    r"|is a link to .+, and that (?:file is gone|file cannot be read|is a folder)"
    r"|Bibliography merge failed|Excel table .+ cannot be read|(?:Claims|Clew) render failed"
)
_UNREADABLE_BIB = re.compile(r"ERROR: Failed to parse \S+\.bib: .+")
_PARTS_MISSING = re.compile(r"(?m)^ERROR: (?P<text>.+ packages are missing.*)$")
_LETTERS_REFUSED = re.compile(r"CJK-NOT-POSSIBLE: (?P<text>.+)")
_INPUT_REFUSED = re.compile(
    r"The compile was refused: it would read outside the project\..*"
)


def _first(pattern: re.Pattern, text: str) -> str | None:
    for line in text.splitlines():
        if pattern.search(line):
            return line.strip()
    return None


def _error(cause: str, message: str, hint: str, context: str) -> LatexDiagnostic:
    return LatexDiagnostic(
        cause=cause,
        severity=SEVERITY_ERROR,
        message=message,
        hint=hint,
        context=context,
    )


def disk_full(log_text: str, console_text: str) -> list[LatexDiagnostic]:
    """The full disk, when a log names one."""
    line = _first(_DISK_FULL, f"{console_text}\n{log_text}")
    return [_error(DISK_FULL, line, DISK_FULL_HINT, line)] if line else []


def refused_input(console_text: str) -> list[LatexDiagnostic]:
    """What was refused before LaTeX ran, and why."""
    absent = _PARTS_MISSING.search(console_text)
    if absent:
        text = absent["text"]
        return [_error(LETTERS_NOT_INSTALLED, text, SERVER_SIDE_HINT, text)]
    letters = _LETTERS_REFUSED.search(console_text)
    if letters:
        text = letters["text"]
        hint = TEMPLATE_HINT
        return [_error(LETTERS_NOT_IN_TEMPLATE, text, hint, text)]
    match = _INPUT_REFUSED.search(console_text)
    if not match:
        return []
    return [_error(INPUT_REFUSED, match[0], INPUT_REFUSED_HINT, match[0])]


def without_latex_error(console_text: str, tail: str) -> LatexDiagnostic:
    """Why a compile failed whose logs hold no error of the text.

    ``tail`` is the end of the log, kept as the details.
    """
    broken = _first(_ENGINE_BROKEN, console_text)
    if broken is None:
        stopped = _first(_UNREADABLE_BIB, console_text) or _first(
            _CHECK_STOPPED, console_text
        )
        if stopped:
            return _error(CHECK_FAILED, stopped, CHECK_FAILED_HINT, tail)
    return _error(
        ENGINE_FAILED,
        broken or "The compile failed without a recognisable LaTeX error",
        SERVER_SIDE_HINT,
        tail,
    )


__all__ = [
    "CHECK_FAILED_HINT",
    "DISK_FULL_HINT",
    "INPUT_REFUSED_HINT",
    "SERVER_SIDE_HINT",
    "TEMPLATE_HINT",
    "disk_full",
    "refused_input",
    "without_latex_error",
]

# EOF
