#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_by_itself.py

"""The PDF of a whole paper that nobody asked for with a button.

Whoever chooses the whole paper wants to see it as it is now. Where an operator
allows it, the server makes that PDF by itself: only when the paper changed
since the last one, in the same places and limits as the button's, and only as
long as a page waits for it. Off unless ``SCITEX_WRITER_COMPILE_BY_ITSELF`` is
set, and off without compile places.
"""

from __future__ import annotations

import os
import re
import time
from contextlib import contextmanager
from contextvars import ContextVar
from typing import Callable, Iterator, Optional

from .._utils._known_sums import KnownSums
from .._utils._paper_languages import in_language
from .._utils._workspace_files import UNREADABLE, WorkspaceFiles
from ._slot_files import LEFT_OUT
from ._turned_off import compile_places, compiling_is_off

BY_ITSELF_ENV = "SCITEX_WRITER_COMPILE_BY_ITSELF"
#: A page asks how far the PDF is every second or so. So long without a
#: question, and nobody waits for it any more.
WANTED_SECONDS = 20.0
#: What a paper is made of, beside what stands in the folder of the document.
SHARED = ("00_shared", "config")
#: Written by Writer itself before a compile: nobody's change of the paper.
OUR_OWN = re.compile(
    r"00_shared/(?:scitex_writer_version\.tex|scitex-writer-icon\.pdf|\w+_rendered\.tex)"
)

_SUMS = KnownSums()


def made_by_itself_here() -> bool:
    """Whether this server makes the PDF of a whole paper by itself."""
    said = os.environ.get(BY_ITSELF_ENV, "").strip().lower()
    on = said not in ("", "0", "false", "no", "off")
    return on and bool(compile_places()) and not compiling_is_off()


class CalledOff(BaseException):
    """Nobody waits for this PDF any more. No failure, and never told as one:
    like the end of a task, it passes everything that catches errors."""


class Job:
    """One compile: whether it is still wanted, and which files it made."""

    def __init__(self, by_itself: bool = False, clock: Callable = time.monotonic):
        self._clock, self._by_itself = clock, by_itself
        self._until = clock() + WANTED_SECONDS
        self.made: set = set()

    def wanted(self) -> None:
        """A page asked for it just now."""
        if self._until != float("-inf"):  # what was called off stays so
            self._until = self._clock() + WANTED_SECONDS

    @property
    def by_itself(self) -> bool:
        return self._by_itself

    def call_off(self) -> None:
        self._until = float("-inf")

    @property
    def called_off(self) -> bool:
        return self._by_itself and self._clock() > self._until


_JOB: ContextVar[Optional[Job]] = ContextVar("writer_compile_job", default=None)


@contextmanager
def working_on(job: Job) -> Iterator[None]:
    """What this thread compiles belongs to *job*."""
    token = _JOB.set(job)
    try:
        yield
    finally:
        _JOB.reset(token)


def go_on() -> None:
    """Raises :class:`CalledOff` when nobody waits for this compile any more."""
    job = _JOB.get()
    if job is not None and job.called_off:
        raise CalledOff


def note_made(answer: dict) -> None:
    """Remember which files of the paper the engine wrote."""
    job, files = _JOB.get(), answer.get("files")
    if job is not None and isinstance(files, list):
        job.made.update(str(f.get("path")) for f in files if isinstance(f, dict))


def state_of(files: WorkspaceFiles, folder: str, language: Optional[str]) -> dict:
    """The sum of every file the document in *folder* is made of.

    Not the PDFs and logs beside them: the PDF of one language would make the
    one of another look old.
    """
    tops = [*SHARED, f"{folder}/contents"]
    if language:
        tops.append(in_language("", language))
    found = [f"{folder}/base.tex"]
    for top in tops:
        start = files.workspace / top
        if start.is_symlink():
            continue
        for root, names, here in os.walk(start):
            names[:] = [n for n in names if n not in LEFT_OUT]
            at = os.path.relpath(root, files.workspace)
            found.extend(os.path.join(at, name) for name in here)
    state = {}
    for path in found:
        if OUR_OWN.fullmatch(path):
            continue
        try:
            with files.open(path) as stream:
                state[path] = _SUMS.of(stream)
        except UNREADABLE:
            state[path] = ""
    return state


def made_from(before: dict, after: dict, made: set) -> dict:
    """What the paper has to look like for this PDF to be the one of now.

    What the engine wrote counts as it is afterwards; anything else as it was
    before, so that a change during the compile is a change.
    """
    kept = {name: said for name, said in before.items() if name not in made}
    return {**kept, **{name: after[name] for name in made if name in after}}


__all__ = [
    "BY_ITSELF_ENV",
    "CalledOff",
    "Job",
    "go_on",
    "made_by_itself_here",
    "made_from",
    "note_made",
    "state_of",
    "working_on",
]

# EOF
