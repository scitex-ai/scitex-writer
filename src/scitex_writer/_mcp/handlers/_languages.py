#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""For the agent that keeps the original (SSOT) of a paper in several languages."""

from __future__ import annotations

import time
from pathlib import Path

from scitex_sdk.file_versions import FileChanged

from ..._utils._in_step import mark_in_step, waiting
from ..._utils._paper_languages import (
    in_language,
    paper_languages,
    papers_kept_below,
)
from ..._utils._workspace_files import AccessError, WorkspaceFiles
from ..utils import resolve_project_path


def list_language_changes(project_dir: str, quiet_for: float = 0) -> dict:
    """What people changed in a language and the original has not got, and the reverse.

    ``quiet_for``: leave out what was saved in the last so many seconds.
    """
    try:
        files = WorkspaceFiles(resolve_project_path(project_dir))
        original, others = paper_languages(files)
        found = [
            one.to_dict() for one in waiting(files) if _quiet(files, one, quiet_for)
        ]
    except (OSError, AccessError) as error:
        return {"success": False, "error": str(error)}
    named = {"original": original, "languages": others}
    return {"success": True, **named, "waiting": found}


def list_waiting_papers(folder: str, quiet_for: float = 0) -> dict:
    """The papers below ``folder`` whose original lacks something, for a host.

    It says where an agent has something to do, and nothing about the texts.
    A paper that cannot be read is counted, and the others are still listed.
    """
    papers, not_read = [], 0
    try:
        for paper in papers_kept_below(Path(folder)):
            found = list_language_changes(str(paper), quiet_for)
            if not found["success"]:
                not_read += 1
            elif found["waiting"]:
                papers.append({"project_dir": str(paper), "texts": len(found["waiting"])})
    except OSError as error:
        reason = error.strerror or type(error).__name__
        return {"success": False, "error": f"A folder could not be read ({reason})"}
    return {"success": True, "papers": papers, "not_read": not_read}


def _quiet(files: WorkspaceFiles, one, seconds: float) -> bool:
    if seconds <= 0:
        return True
    saved = []
    for name in (one.path, in_language(one.path, one.language)):
        try:
            saved.append((files.workspace / name).stat().st_mtime)
        except FileNotFoundError:
            continue  # the original does not have this section yet
    return time.time() - max(saved, default=0) >= seconds


def mark_language_in_step(
    project_dir: str, language: str, path: str, version: str, original_version: str
) -> dict:
    """Say that a text and the original mean the same now."""
    try:
        files = WorkspaceFiles(resolve_project_path(project_dir))
        mark_in_step(files, language, path, version, original_version)
    except FileChanged:
        error = "A text was changed after it was read. List the changes again."
        return {"success": False, "code": "file_changed", "error": error}
    except (OSError, ValueError, AccessError) as error:
        return {"success": False, "error": str(error)}
    return {"success": True, "language": language, "path": path}


# EOF
