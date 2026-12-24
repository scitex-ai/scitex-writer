#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_turned_off.py

"""Compiling can be turned off on a server, and every compile path says so.

An operator turns it off with ``SCITEX_WRITER_COMPILE_OFF``, read each time a
compile is asked for. :func:`compiling_is_off` is the only Python reader of
the setting; the shell engine reads it in
``scripts/shell/modules/turned_off.src``. Both refuse with the same sentence
and the same exit code, before any engine starts.

An engine script that answers with that sentence is understood too
(:func:`says_turned_off`), whatever its exit code.

A server can also name *compile places* (``SCITEX_WRITER_COMPILE_SLOTS``, see
``_slots``): folders shared with separate containers that run the engine. Then
compiling works, but never in this process: :func:`engine_stays_out` is true
with either setting, and everything that would start an engine asks it.

STDLIB ONLY at import: the compile worker (``_rest/_pool.py``) loads this file
without the package.
"""

from __future__ import annotations

import os

COMPILE_OFF_ENV = "SCITEX_WRITER_COMPILE_OFF"

#: The compile places of this server: folders separated by ":".
COMPILE_SLOTS_ENV = "SCITEX_WRITER_COMPILE_SLOTS"

#: The reason in results, in the event log and in the editor.
TURNED_OFF = "turned-off"

TURNED_OFF_SENTENCE = (
    "Compiling is temporarily turned off on this server. Your files are unchanged."
)

#: What a direct start of the engine is told where compile places are named.
IN_CONTAINERS_SENTENCE = (
    "This server compiles in separate containers, never in this process."
)

#: Exit code of a refused compile (EX_UNAVAILABLE of sysexits.h).
EXIT_COMPILE_OFF = 69

_COMPILING_WORKS = frozenset({"", "0", "false", "no", "off"})


def switched_off() -> bool:
    """True when an operator set the switch, whether or not there are places."""
    value = os.environ.get(COMPILE_OFF_ENV, "")
    return value.strip().lower() not in _COMPILING_WORKS


def compile_places() -> list:
    """The folders of this server's compile places; empty when it has none."""
    value = os.environ.get(COMPILE_SLOTS_ENV, "")
    return [folder.strip() for folder in value.split(":") if folder.strip()]


def compiling_is_off() -> bool:
    """True when nothing can be compiled here: switched off, and no places."""
    return switched_off() and not compile_places()


def engine_stays_out() -> bool:
    """True when no engine may start in this process or as its child."""
    return switched_off() or bool(compile_places())


class EngineStaysOut(RuntimeError):
    """An engine was about to start in a process that must not run one."""


def require_engine_allowed() -> None:
    """The last check before an engine process; :class:`EngineStaysOut`."""
    if compiling_is_off():
        raise EngineStaysOut(TURNED_OFF_SENTENCE)
    if engine_stays_out():
        raise EngineStaysOut(IN_CONTAINERS_SENTENCE)


def says_turned_off(stderr: str | None) -> bool:
    """True when an engine script refused because compiling is turned off."""
    return any(
        line.strip() == f"ERROR: {TURNED_OFF_SENTENCE}"
        for line in (stderr or "").splitlines()
    )


def _record(project_dir, doc_type, entry_point, attempt_id) -> None:
    from ._event_log import EVENT_REFUSAL, record_event

    record_event(
        project_dir,
        EVENT_REFUSAL,
        reason=TURNED_OFF,
        doc_type=doc_type,
        entry_point=entry_point,
        attempt_id=attempt_id,
        detail=TURNED_OFF_SENTENCE,
    )


def turned_off_result(
    project_dir=None, doc_type=None, *, attempt_id=None, **fields
):
    """The refusal as a ``CompilationResult``; recorded when a project is named."""
    from .._dataclasses import CompilationResult

    if project_dir is not None:
        _record(project_dir, doc_type, "runner", attempt_id)
    return CompilationResult(
        success=False,
        exit_code=EXIT_COMPILE_OFF,
        stdout="",
        stderr=f"ERROR: {TURNED_OFF_SENTENCE}",
        message=TURNED_OFF_SENTENCE,
        **fields,
    )


def turned_off_answer(project_dir=None, doc_type=None, *, attempt_id=None) -> dict:
    """The refusal as the dict the project-level compile functions return."""
    from ._diagnostics import diagnose_exception, explain_reason

    if project_dir is not None:
        _record(project_dir, doc_type, "mcp", attempt_id)
    return {
        "success": False,
        "reason": TURNED_OFF,
        "exit_code": EXIT_COMPILE_OFF,
        "error": TURNED_OFF_SENTENCE,
        "stderr": f"ERROR: {TURNED_OFF_SENTENCE}",
        "diagnostics": diagnose_exception(
            TURNED_OFF_SENTENCE, cause=TURNED_OFF, hint=explain_reason(TURNED_OFF)[1]
        ),
    }


__all__ = [
    "COMPILE_OFF_ENV",
    "COMPILE_SLOTS_ENV",
    "EngineStaysOut",
    "EXIT_COMPILE_OFF",
    "TURNED_OFF",
    "TURNED_OFF_SENTENCE",
    "compile_places",
    "compiling_is_off",
    "engine_stays_out",
    "require_engine_allowed",
    "says_turned_off",
    "switched_off",
    "turned_off_answer",
    "turned_off_result",
]

# EOF
