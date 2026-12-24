#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_slots.py

"""The host side of compile slots: run a project's engine in a container.

A host that serves other people's projects names its slots in
``SCITEX_WRITER_COMPILE_SLOTS`` (folders separated by ":", each shared with one
``_slot_worker`` container). Then no compile of this process (editor, MCP tools,
Python API) starts an engine here: a copy of the workspace goes into a free
slot, the worker runs the engine on the copy, and the files it made or changed
are copied back.

A slot takes one project at a time. The worker names itself anew in
``out/ready.json`` at every start, and only the worker can write there; the host
claims it by renaming a finished copy to ``in/job-<name>`` (the rename succeeds
for one of two that try). Who may try next is decided in ``_slot_queue``; what
is copied, and what is believed of the files that come back, in ``_slot_files``.
"""

from __future__ import annotations

import json
import os
import secrets
import shutil
import subprocess
import time
from pathlib import Path
from typing import Iterable, Mapping, Optional

from . import _slot_queue as queue
from ._slot_content import NAME as SNIPPET_NAME
from ._slot_content import RESULT, SUFFIXES
from ._slot_files import (
    PREAMBLE_SUFFIXES,
    SlotUnavailable,
    copy_in,
    read_text,
    readable,
    take_back,
)
from ._slot_words import PLACE_DOWN, PLACE_LOST, SERVER_BUSY
from ._slot_worker import (
    ALIVE,
    CONTENT,
    DOCUMENT,
    FLAG,
    FORMAT,
    NAME,
    PROJECT,
    READY,
    SETTINGS,
    SNIPPET,
)
from ._turned_off import compile_places

#: A worker that has not said "ready" for this long is not there.
FRESH_SECONDS = 15.0
#: No worker at all for this long: the compile places are down, not busy. A
#: machine under load takes many seconds to start a container again.
DOWN_SECONDS = 120.0
#: A worker that has a job and gives no sign for this long is gone.
LOST_SECONDS = 45.0
#: How long a compile waits for its turn: a paper; a preview, whose request must
#: be answered before a proxy gives up (it asks again and keeps its place).
QUEUE_SECONDS = 900.0
PREVIEW_QUEUE_SECONDS = 20.0
#: Longest compile in a slot, whatever the caller asks for.
SLOT_SECONDS = 600.0
#: Beyond its limit: copying, ending and giving back.
GRACE_SECONDS = 120.0
POLL_SECONDS = 0.2
#: Where copies are prepared (``in/<this>``), and when one counts as left over.
PRIVATE = ".private"
QUEUE = "queue"
LEFT_SECONDS = 3600.0

#: Said in the log of a paper that was compiled in a slot.
NO_HISTORY_NOTE = (
    "Note: no comparison with an earlier version and no archive copy is made on "
    "this server; the PDF of the paper is not affected."
)


def configured_slots() -> list:
    """The host's slots; empty where the engine runs in this process."""
    return [Path(folder) for folder in compile_places()]


def queue_place(project_dir, kind: str = DOCUMENT) -> Optional[dict]:
    """``{"place", "waiting", "behind_own"}`` while a compile of the project waits."""
    slots = configured_slots()
    if not slots:
        return None
    line = slots[0] / "in" / PRIVATE / QUEUE
    return queue.place_of(line, Path(project_dir).resolve(), kind)


def run_in_slot(
    project_dir,
    doc_type: str,
    flags: Iterable[str],
    settings: Mapping[str, str],
    timeout: float,
    *,
    slots: Optional[list] = None,
    queue_seconds: float = QUEUE_SECONDS,
) -> subprocess.CompletedProcess:
    """Run ``compile.sh <doc_type> <flags>`` on the workspace in a slot.

    Answers as ``subprocess.run`` would, ``TimeoutExpired`` included. Raises
    :class:`SlotUnavailable`, or ``InputPathRefused`` for a project whose links
    lead outside it.
    """
    project = Path(project_dir).resolve()
    timeout = min(float(timeout), SLOT_SECONDS)
    job = {
        "kind": DOCUMENT,
        "doc_type": doc_type,
        "flags": [flag for flag in flags if FLAG.fullmatch(flag)],
        "settings": {k: v for k, v in settings.items() if SETTINGS.fullmatch(k) and v},
        "timeout": timeout,
    }
    before: dict = {}
    left_out: list = []

    def fill(staging: Path, beat) -> None:
        before.clear()
        left_out.clear()
        copied = copy_in(project, staging / PROJECT, beat=beat, notes=left_out)
        before.update(copied)

    def take(source: Path, answer: dict, beat) -> list:
        return left_out + take_back(project, source, answer, before, beat)

    asked = (project, doc_type)
    answer, notes = _run_job(job, fill, take, asked, slots, queue_seconds)
    stdout, stderr = str(answer.get("stdout", "")), str(answer.get("stderr", ""))
    if notes:
        stderr = "\n".join([stderr, *notes])
    command = ["compile.sh", doc_type, *job["flags"]]
    if answer.get("timed_out"):
        raise subprocess.TimeoutExpired(command, timeout, stdout, stderr)
    code = _code(answer.get("returncode"))
    return subprocess.CompletedProcess(command, code, stdout, stderr)


def compile_content_in_slot(
    build: Path,
    project_dir,
    *,
    name: str,
    color_mode: str,
    timeout: float,
    keep_aux: bool,
    document: Optional[str],
    latex_program: str,
    slots: Optional[list] = None,
    queue_seconds: float = PREVIEW_QUEUE_SECONDS,
) -> dict:
    """Compile ``build/body.tex`` (with ``build/figures``) in a slot.

    The files the compile made come to *build* as ``<name>.<suffix>``. Returns
    ``{success, exit_code, stdout, stderr, message}`` as the slot's own
    ``compile_content`` answered. Raises as :func:`run_in_slot` does.
    """
    project = Path(project_dir).resolve() if project_dir else None
    timeout = min(float(timeout), SLOT_SECONDS)
    options = {
        "color_mode": color_mode,
        "keep_aux": bool(keep_aux),
        "document": document,
        "latex_program": latex_program,
        "in_project": project is not None,
    }
    job = {"kind": CONTENT, "options": options, "timeout": timeout}
    made: dict = {}

    def fill(staging: Path, beat) -> None:
        if project is not None:
            copy_in(project, staging / PROJECT, PREAMBLE_SUFFIXES, beat=beat)
        snippet = staging / SNIPPET
        snippet.mkdir()
        shutil.copyfile(build / "body.tex", snippet / "body.tex")
        if (build / "figures").is_dir():
            shutil.copytree(build / "figures", snippet / "figures")
        readable(snippet)

    def take(source: Path, answer: dict, beat) -> list:
        for suffix in SUFFIXES:
            built = source / f"{SNIPPET_NAME}{suffix}"
            if built.is_file():
                shutil.copyfile(built, build / f"{name}{suffix}")
        if (source / RESULT).is_file():
            said = json.loads(read_text(source / RESULT))
            made.update(said if isinstance(said, dict) else {})
        return []

    asked = (project, name)
    answer, _ = _run_job(job, fill, take, asked, slots, queue_seconds)
    if answer.get("timed_out"):
        raise subprocess.TimeoutExpired(["compile content"], timeout)
    if not made:
        raise SlotUnavailable(PLACE_LOST, str(answer.get("stderr", ""))[-2000:])
    built = (build / f"{name}.pdf").is_file()
    return {
        "success": made.get("success") is True and built,
        "exit_code": _code(made.get("exit_code")),
        **{key: str(made.get(key) or "") for key in ("stdout", "stderr", "message")},
    }


def _code(value) -> int:
    """An exit code; an answer without a usable one is a failure."""
    return value if isinstance(value, int) and not isinstance(value, bool) else 1


def _run_job(job, fill, take, asked, slots, queue_seconds) -> tuple:
    """Wait for a slot, run *job* there: ``(answer, notes of take)``.

    *asked* is ``(project or None, name)``: what the queue tells apart. Whose
    compile it is: ``_slot_queue.compiling_for``.
    """
    slots = configured_slots() if slots is None else list(slots)
    if not slots:
        raise SlotUnavailable(PLACE_DOWN, "no compile place is named")
    line = _private(slots[0]) / QUEUE
    line.mkdir(mode=0o700, exist_ok=True)
    ticket = queue.Ticket(line, asked[0], job["kind"], asked[1])
    try:
        slot, taken = _submit(job, fill, slots, ticket, queue_seconds)
    except BaseException as none:
        # A busy server's ticket stays a moment, for the page's next try.
        if getattr(none, "reason", None) == SERVER_BUSY:
            ticket.keep()
        else:
            ticket.leave()
        raise
    try:
        answer = _wait(slot, taken, job["timeout"] + GRACE_SECONDS, ticket)
        if answer.get("error"):
            raise SlotUnavailable(PLACE_LOST, str(answer["error"])[:500])
        given = slot / "out" / f"files-{taken}"
        return answer, take(given, answer, ticket.refresh)
    finally:
        shutil.rmtree(slot / "in" / f"job-{taken}", ignore_errors=True)
        ticket.leave()


def _said(slot: Path, file: str) -> Optional[tuple]:
    """``(name, time)`` of what the slot's worker last wrote to *file*."""
    try:
        said = json.loads(read_text(slot / "out" / file))
        name, at = str(said["name"]), float(said["at"])
        if said["format"] != FORMAT:
            return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return (name, at) if NAME.fullmatch(name) else None


def _ready(slot: Path) -> Optional[str]:
    """The name of the worker waiting in *slot*, if one is."""
    said = _said(slot, READY)
    if said is None or time.time() - said[1] > FRESH_SECONDS:
        return None
    return None if (slot / "in" / f"job-{said[0]}").exists() else said[0]


def _silent_for(slot: Path) -> float:
    """Seconds since the slot's worker, waiting or at work, last gave a sign.

    A worker of another version is no worker. Before the first sign, the slot's
    own age counts: its worker may be starting.
    """
    out = slot / "out"
    signs = [sign for sign in (_said(slot, READY), _said(slot, ALIVE)) if sign]
    if signs:
        return time.time() - max(at for _, at in signs)
    if not out.is_dir() or ((out / READY).exists() and not _said(slot, READY)):
        return float("inf")
    return time.time() - out.stat().st_mtime


def _submit(job: dict, fill, slots: list, ticket, queue_seconds: float) -> tuple:
    """Put the job into a slot when its turn has come: ``(slot, name)``."""
    started = time.monotonic()
    while True:
        ready = [(slot, name) for slot in slots if (name := _ready(slot))]
        index = ticket.take([str(slot) for slot, _ in ready])
        if index is not None:
            slot, name = ready[index]
            if _put(job, fill, slot, name, ticket.refresh):
                return slot, name
            ticket.back_to_the_line()
            continue
        if min(_silent_for(slot) for slot in slots) >= DOWN_SECONDS:
            raise SlotUnavailable(PLACE_DOWN)
        if time.monotonic() - started >= queue_seconds:
            raise SlotUnavailable(SERVER_BUSY)
        time.sleep(POLL_SECONDS * 2)


def _put(job: dict, fill, slot: Path, name: str, beat) -> bool:
    """Copy the job into *slot* for the worker *name*; False when it was taken."""
    staging = _staging(slot, name)
    try:
        fill(staging, beat)
        (staging / "job.json").write_text(json.dumps(job), encoding="utf-8")
        os.chmod(staging / "job.json", 0o644)
        if _ready(slot) != name:
            return False  # taken, or started anew, while this was copied
        try:
            os.rename(staging, slot / "in" / f"job-{name}")
        except OSError as exc:
            if isinstance(exc, FileExistsError) or exc.errno in (39, 17):
                return False  # another compile was first
            raise
        return True
    finally:
        shutil.rmtree(staging, ignore_errors=True)


def _private(slot: Path) -> Path:
    """The host's own folder in *slot*, that no engine can look into."""
    private = slot / "in" / PRIVATE
    try:
        private.mkdir(mode=0o700, exist_ok=True)
        os.chmod(private, 0o700)
    except OSError as exc:
        raise SlotUnavailable(PLACE_DOWN, f"{type(exc).__name__}: {slot}") from exc
    return private


def _staging(slot: Path, name: str) -> Path:
    """A new folder to copy into, that no engine in the slot can look into.

    Two compiles may aim at one slot; the engine of the first runs while the
    second still copies. What a process of the host left when it was killed is
    removed here: *name* waits, so every other job of the slot is over.
    """
    private = _private(slot)
    for left in (slot / "in").glob("job-*"):
        if left.name != f"job-{name}":
            shutil.rmtree(left, ignore_errors=True)
    for left in private.iterdir():
        try:
            if left.name != QUEUE and time.time() - left.stat().st_mtime > LEFT_SECONDS:
                shutil.rmtree(left, ignore_errors=True)
        except OSError:
            continue  # its own process has just moved it
    staging = private / secrets.token_hex(8)
    staging.mkdir(mode=0o755)
    return staging


def _wait(slot: Path, name: str, seconds: float, ticket) -> dict:
    """The worker's answer; :class:`SlotUnavailable` when it cannot come."""
    done = slot / "out" / f"done-{name}.json"
    deadline = time.monotonic() + seconds
    last, seen = None, time.monotonic()
    while time.monotonic() < deadline:
        ticket.refresh()
        if done.exists():
            answer = json.loads(read_text(done))
            if isinstance(answer, dict):
                return answer
            break
        ready = _said(slot, READY)
        if ready and ready[0] != name:
            break  # the container ended with the job, and started anew
        sign = _said(slot, ALIVE)
        if sign != last:
            last, seen = sign, time.monotonic()
        elif time.monotonic() - seen > LOST_SECONDS:
            break  # the container is gone and does not come back
        time.sleep(POLL_SECONDS)
    raise SlotUnavailable(PLACE_LOST)


__all__ = [
    "NO_HISTORY_NOTE",
    "SlotUnavailable",
    "compile_content_in_slot",
    "configured_slots",
    "queue_place",
    "run_in_slot",
]

# EOF
