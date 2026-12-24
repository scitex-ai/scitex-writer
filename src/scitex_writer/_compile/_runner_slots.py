#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_runner_slots.py

"""``run_compile`` on a server that compiles in separate containers.

The project-level functions (``scitex_writer.compile``) already render the
claims, wait for a compile place and word every outcome; this turns their answer
into the ``CompilationResult`` the callers of ``run_compile`` expect.
"""

from __future__ import annotations

import time
from pathlib import Path

from .._dataclasses import CompilationResult
from ._artifacts import _find_output_files
from ._parser import parse_output


def run_compile_in_slot(
    doc_type: str,
    project_dir: Path,
    *,
    timeout: int | None = None,
    track_changes: bool = False,
    no_figs: bool = False,
    quiet: bool = False,
    verbose: bool = False,
    log_callback=None,
    progress_callback=None,
) -> CompilationResult:
    """Compile in a slot. The engine's lines reach *log_callback* at its end."""
    from .. import compile as api

    options = {"timeout": timeout, "no_diff": True, "quiet": quiet}
    if doc_type == "revision":
        options["track_changes"] = track_changes
    else:
        options["no_figs"] = no_figs
    if doc_type == "manuscript":
        options["verbose"] = verbose
    compiles = {
        "manuscript": api.manuscript,
        "supplementary": api.supplementary,
        "revision": api.revision,
    }
    if doc_type not in compiles:
        error = f"Unknown doc_type {doc_type!r}; expected one of {sorted(compiles)}"
        return CompilationResult(success=False, exit_code=127, stdout="", stderr=error)

    if progress_callback:
        progress_callback(0, "Starting compilation...")
    started = time.monotonic()
    answer = compiles[doc_type](str(project_dir), **options)
    stdout, stderr = answer.get("stdout") or "", answer.get("stderr") or ""
    if log_callback:
        for line in f"{stdout}\n{stderr}".splitlines():
            log_callback(line)
    success = bool(answer.get("success"))
    pdf = log = None
    if success:
        pdf, _, log = _find_output_files(Path(project_dir), doc_type)
    errors, warnings = parse_output(stdout, stderr, log_file=log)
    if not success:
        errors = [*(answer.get("errors") or [answer.get("error") or ""]), *errors]
    if progress_callback:
        progress_callback(100, "Complete!" if success else "Compilation failed")
    return CompilationResult(
        success=success,
        exit_code=0 if success else answer.get("exit_code") or 1,
        stdout=stdout,
        stderr=stderr or ("" if success else answer.get("error") or ""),
        output_pdf=pdf,
        log_file=log,
        duration=time.monotonic() - started,
        errors=errors,
        warnings=[*(answer.get("warnings") or []), *warnings],
        message=answer.get("message") or answer.get("error"),
    )


__all__ = ["run_compile_in_slot"]

# EOF
