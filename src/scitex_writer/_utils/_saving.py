#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_saving.py

"""Saving for the Python functions and the MCP tools, which answer with a dict.

The rule is the editor's: a save that names the version it is based on is
refused when somebody else changed the file meanwhile.
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from scitex_sdk.file_versions import (
    NO_FILE,
    FileBusy,
    FileChanged,
    combined_version,
    file_busy_body,
    file_changed_body,
    file_version,
)

from ._in_use import InUse
from ._workspace_files import WorkspaceFiles

__all__ = ["float_version", "refused", "save_float"]


def refused(exc: Exception) -> dict:
    """The answer of a function that wrote nothing because of ``exc``."""
    if isinstance(exc, FileChanged):
        body = file_changed_body(exc, language="en")
        if exc.expected == NO_FILE and exc.current != NO_FILE:
            # Nobody opened it: the caller wanted a new one.
            body["error"] = (
                f"{exc.path} is already there. Nothing was written. Choose another "
                "name, or, to replace it, send the version it has now."
            )
        else:
            body["error"] += " Read it again before you change it."
        return body
    if isinstance(exc, FileBusy):
        return file_busy_body(exc, language="en")
    if isinstance(exc, InUse):
        until = datetime.fromtimestamp(exc.hold.until, timezone.utc)
        return {
            "success": False,
            "code": exc.code,
            "error": "Somebody is editing this file now. Nothing was written. "
            f"Try again after {until:%H:%M:%S} UTC, and read it again first.",
            "path": exc.path,
            "until": exc.hold.until,
        }
    return {"success": False, "error": str(exc)}


def float_version(folder: Path, names: list[str]) -> str:
    """One version for a table or figure: its caption and its data or image."""
    return combined_version({name: _version(folder / name) for name in names})


def _version(path: Path) -> str:
    # Through a link: a project figure is linked into the manuscript.
    return file_version(path.resolve()) if path.exists() else NO_FILE


def save_float(
    folder: Path,
    caption: str,
    caption_text: str,
    other: str,
    data: bytes,
    version: Optional[str] = None,
    link_to: Optional[Path] = None,
) -> dict:
    """Write the caption file and the data or image beside it, together.

    ``version`` is the :func:`float_version` this is based on. Without it, or
    with ``"none"``, a new table or figure is made and a taken name is refused:
    nothing is replaced that the caller has not read. With ``link_to`` the
    second file is a link to it instead of a copy of ``data``. Returns
    ``{"version": ..., "replaced": whether something was there}``.
    """
    files = WorkspaceFiles(folder)
    names = [caption, other]
    expected = NO_FILE if version is None else version
    files.refuse_if_held(other)
    before = {}

    def change(_old: Optional[bytes]) -> bytes:
        before["version"] = current = float_version(folder, names)
        if expected != current:
            raise FileChanged(current, expected=expected, path=caption)
        if link_to is None:
            files.replace_entry(other, data)
        else:
            files.link_entry(other, link_to)
        return caption_text.encode("utf-8")

    files.change(caption, change)
    return {
        "version": float_version(folder, names),
        "replaced": before["version"] != NO_FILE,
    }


# EOF
