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

from scitex_logging import getLogger

from .._dataclasses.config import DOC_TYPE_DIRS
from .._utils._gone_links import gone_in_document
from . import _slot_queue as queue
from ._by_itself import go_on, note_made
from ._slot_content import NAME as SNIPPET_NAME
from ._slot_content import RESULT, SUFFIXES
from ._slot_files import (
    SlotUnavailable,
    copy_in,
    copy_preview_in,
    read_text,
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

logger = getLogger("scitex_writer.compile")

#: How many compiles run together; empty: as many as there are slots. With fewer
#: than slots the rest are spare: a container that comes back after its job keeps
#: nobody waiting.
AT_ONCE_ENV = "SCITEX_WRITER_COMPILE_AT_ONCE"

#: A worker that has not said "ready" for this long is not there.
FRESH_SECONDS = 15.0
#: No worker at all for this long: the compile places are down, not coming back.
#: Measured with a disk at its limit (2026-12-25): of 14 containers 9 were back
#: within 20 s, 12 within 200 s, the last after 252 s; and the end of one was
#: noticed only after 198 s.
DOWN_SECONDS = 420.0
#: Who asks while they are down is not sent away at once: they may be back.
HOLD_SECONDS = 60.0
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
    """Where a waiting compile of the project stands, else ``None``.

    ``{"place", "waiting", "behind_own", "coming_back"}``; the last is true while
    no slot can take a compile although too few are at work: they are being made
    ready again after the compiles before.
    """
    slots = configured_slots()
    if not slots:
        return None
    line = slots[0] / "in" / PRIVATE / QUEUE
    place = queue.place_of(line, Path(project_dir).resolve(), kind)
    if place is not None:
        free = any(_ready(slot) for slot in slots)
        place["coming_back"] = not free and (
            queue.running(queue.tickets(line)) < at_once(slots)
        )
    return place


def at_once(slots: list) -> int:
    """How many compiles may run together on *slots*."""
    value = os.environ.get(AT_ONCE_ENV, "").strip()
    if not value:
        return len(slots)
    if not value.isdigit() or int(value) < 1:
        raise SlotUnavailable(PLACE_DOWN, f"{AT_ONCE_ENV} is no number")
    return min(int(value), len(slots))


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
    flags = job["flags"]
    gone = gone_in_document(
        project,
        DOC_TYPE_DIRS.get(doc_type, doc_type),
        no_figs=bool({"--no_figs", "--no-figs", "-nf"} & {*flags}),
        no_tables=bool({"--no_tables", "--no-tables", "-nt"} & {*flags}),
    )
    if gone:
        return subprocess.CompletedProcess(["compile.sh", doc_type], 1, "", gone)
    before: dict = {}
    left_out: list = []

    def fill(staging: Path, beat) -> None:
        before.clear()
        left_out.clear()
        copied = copy_in(project, staging / PROJECT, beat=beat, notes=left_out)
        before.update(copied)

    def take(source: Path, answer: dict, beat) -> list:
        note_made(answer)
        return left_out + take_back(project, source, answer, before, beat)

    asked = queue.asked_for(project, doc_type)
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
    staged_pictures: Optional[dict[str, Path]] = None,
    explicit_figures: tuple[str, ...] = (),
    preamble_dir: str | None = None,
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
        copy_preview_in(
            Path(preamble_dir) if preamble_dir else project,
            staging / PROJECT,
            staging / SNIPPET,
            build,
            staged_pictures or {},
            explicit_figures,
            beat,
        )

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
    line = slots[0] / "in" / PRIVATE / QUEUE
    began = time.monotonic()
    try:
        private_folder(slots[0])
        line.mkdir(mode=0o700, exist_ok=True)
        ticket = queue.Ticket(line, asked[0], job["kind"], asked[1])
    except SlotUnavailable as none:
        _note(none, job, slots, began, line)
        raise
    try:
        slot, taken = _submit(job, fill, slots, ticket, queue_seconds)
    except BaseException as none:
        _note(none, job, slots, began, line)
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
    except SlotUnavailable as lost:
        _note(lost, job, [slot], began, line)
        raise
    finally:
        shutil.rmtree(slot / "in" / f"job-{taken}", ignore_errors=True)
        ticket.leave()


def _note(none, job: dict, slots: list, began: float, line: Path) -> None:
    """One line in the log for every answer that names our side as the reason."""
    reason = getattr(none, "reason", None)
    if reason not in (SERVER_BUSY, PLACE_DOWN, PLACE_LOST):
        return
    states = []
    for slot in slots:
        silent = _silent_for(slot)
        signs = [s for s in (_sign(slot, READY), _sign(slot, ALIVE)) if s]
        back = max(signs, key=lambda s: s["at"])["back_after"] if signs else None
        states.append(
            f"slot {slot.name}: no sign for {silent:.0f} s, "
            + (f"last came back after {back:.0f} s" if back is not None else "no return seen")
        )
    every = queue.tickets(line)
    # Many servers keep errors only; "busy" is no fault, the page asks again.
    write = logger.warning if reason == SERVER_BUSY else logger.error
    write(
        "Compile place: %s after %.0f s, for a %s; %s; at work %d, waiting %d",
        reason,
        time.monotonic() - began,
        "preview" if job["kind"] == CONTENT else "paper",
        "; ".join(states),
        queue.running(every),
        len(every) - queue.running(every),
    )


def _sign(slot: Path, file: str) -> Optional[dict]:
    """What the slot's worker last wrote to *file*: ``name, at, since, back_after``."""
    try:
        said = json.loads(read_text(slot / "out" / file))
        back = said.get("back_after")
        sign = {
            "name": str(said["name"]),
            "at": float(said["at"]),
            "since": float(said.get("since") or 0.0),
            "back_after": None if back is None else float(back),
        }
        if said["format"] != FORMAT or not NAME.fullmatch(sign["name"]):
            return None
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None
    return sign


def _said(slot: Path, file: str) -> Optional[tuple]:
    """``(name, time)`` of what the slot's worker last wrote to *file*."""
    sign = _sign(slot, file)
    return (sign["name"], sign["at"]) if sign else None


def _ready(slot: Path) -> Optional[str]:
    """The name of the worker waiting in *slot*, if one is."""
    said = _said(slot, READY)
    if said is None or time.time() - said[1] > FRESH_SECONDS:
        return None
    return None if (slot / "in" / f"job-{said[0]}").exists() else said[0]


def _waiting_slots(slots: list) -> list:
    """``(slot, name)`` of the waiting workers, the one that waits longest first.

    So the work goes round, and the slot that has just come back is not worn out
    while another one stands idle.
    """
    found = []
    for slot in slots:
        name, sign = _ready(slot), _sign(slot, READY)
        if name and sign:
            found.append((sign["since"], str(slot), slot, name))
    return [(slot, name) for _, _, slot, name in sorted(found)]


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
    started, together = time.monotonic(), at_once(slots)
    while True:
        go_on()
        ready = _waiting_slots(slots)
        index = ticket.take([str(slot) for slot, _ in ready], together)
        if index is not None:
            slot, name = ready[index]
            if _put(job, fill, slot, name, ticket.refresh):
                return slot, name
            ticket.back_to_the_line()
            continue
        waited = time.monotonic() - started
        silent = min(_silent_for(slot) for slot in slots)
        # No folder, or workers of another version: waiting does not help.
        if silent == float("inf") or (
            silent >= DOWN_SECONDS and waited >= min(HOLD_SECONDS, queue_seconds)
        ):
            raise SlotUnavailable(PLACE_DOWN)
        if waited >= queue_seconds:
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


def private_folder(slot: Path) -> Path:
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
    private = private_folder(slot)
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
        go_on()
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
    "at_once",
    "compile_content_in_slot",
    "configured_slots",
    "queue_place",
    "run_in_slot",
]

# EOF
