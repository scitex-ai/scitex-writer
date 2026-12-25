#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_content_slots.py

"""``compile_content`` on a server that compiles in separate containers.

The section preview and every other piece of LaTeX: the staged folder goes to a
compile place, its files come back into the same folder, and the finished PDF is
published as :func:`~scitex_writer._compile.content.compile_content` does.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Optional

from .._dataclasses import CompilationResult
from .._utils._workspace_files import WorkspaceFiles
from ._confine import InputPathRefused
from ._slot_words import (
    LINK_OUTSIDE,
    PLACE_DOWN,
    PLACE_LOST,
    SERVER_BUSY,
    TOO_LARGE,
)

#: Exit codes of a preview no engine judged (sysexits.h), by reason.
EXIT_CODES = {
    SERVER_BUSY: 75,  # EX_TEMPFAIL: worth trying again
    PLACE_DOWN: 69,  # EX_UNAVAILABLE
    PLACE_LOST: 70,  # EX_SOFTWARE
    TOO_LARGE: 65,  # EX_DATAERR
    LINK_OUTSIDE: 77,  # EX_NOPERM
}


class PlaceResult(CompilationResult):
    """A result that names why no compile place gave a PDF."""

    place_reason: Optional[str] = None


def place_reason(result) -> Optional[str]:
    """The reason (``_slot_words``) a preview has no PDF, when that is one."""
    return getattr(result, "place_reason", None)


def compile_staged_in_slot(
    build: Path, project_dir, *, name: str, color_mode: str, timeout: int, **options
) -> CompilationResult:
    """Compile the staged folder *build*; the result ``compile_content`` returns."""
    from ._slots import SlotUnavailable, compile_content_in_slot

    def failed(cls=CompilationResult, **fields) -> CompilationResult:
        return cls(success=False, color_mode=color_mode, temp_dir=build, **fields)

    try:
        made = compile_content_in_slot(
            build,
            project_dir,
            name=name,
            color_mode=color_mode,
            timeout=timeout,
            **options,
        )
    except (SlotUnavailable, InputPathRefused) as refused:
        reason = getattr(refused, "reason", LINK_OUTSIDE)
        result = failed(
            PlaceResult,
            exit_code=EXIT_CODES[reason],
            stdout="",
            stderr=str(refused),
            message=str(refused),
        )
        result.place_reason = reason
        return result
    except subprocess.TimeoutExpired:
        late = f"Content compilation timed out after {timeout} seconds"
        return failed(exit_code=124, stdout="", stderr=late, message=late)

    log = build / f"{name}.log"
    fields = {
        "stdout": made["stdout"],
        "stderr": made["stderr"],
        "log_file": log if log.is_file() else None,
    }
    if not made["success"]:
        code = made["exit_code"] or 1
        message = made["message"] or f"Compilation failed with exit code {code}"
        return failed(exit_code=code, message=message, **fields)
    pdf = build / f"{name}.pdf"
    if project_dir:
        # In one step: a reader sees the earlier preview or this one.
        files = WorkspaceFiles(project_dir)
        preview = f".preview/{name}.pdf"
        files.write_bytes(preview, pdf.read_bytes(), files.workspace)
        pdf = files.workspace / preview
    return CompilationResult(
        success=True,
        exit_code=0,
        output_pdf=pdf,
        color_mode=color_mode,
        temp_dir=build,
        message=f"Content compiled successfully: {name}",
        **fields,
    )


__all__ = ["EXIT_CODES", "compile_staged_in_slot", "place_reason"]

# EOF
