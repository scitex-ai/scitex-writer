#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/languages/_api.py

"""A paper in several languages, whose original (SSOT) an agent keeps.

Usage::

    import scitex_writer as sw
    for one in sw.languages.list_changes("./my-paper")["waiting"]:
        ...  # carry the change of meaning over, then
        sw.languages.mark_in_step(
            "./my-paper", one["language"], one["path"],
            one["version"], one["original_version"],
        )
"""

from .._mcp.handlers._languages import list_language_changes as _list_changes
from .._mcp.handlers._languages import list_waiting_papers as _list_waiting_papers
from .._mcp.handlers._languages import mark_language_in_step as _mark_in_step

try:
    from scitex_dev.decorators import supports_return_as as _supports_return_as
except ImportError:  # scitex_dev optional -- degrade to a no-op decorator

    def _supports_return_as(fn):
        return fn


@_supports_return_as
def list_changes(project_dir: str, quiet_for: float = 0) -> dict:
    """What people changed in a language and the original lacks, and the reverse.

    ``quiet_for=120`` leaves out a text that was saved in the last two minutes.
    """
    return _list_changes(project_dir, quiet_for)


@_supports_return_as
def mark_in_step(
    project_dir: str, language: str, path: str, version: str, original_version: str
) -> dict:
    """Say that a text and the original mean the same; refused after a later change."""
    return _mark_in_step(project_dir, language, path, version, original_version)


@_supports_return_as
def list_waiting_papers(folder: str, quiet_for: float = 0) -> dict:
    """The papers below ``folder`` that have something waiting, for a host."""
    return _list_waiting_papers(folder, quiet_for)


__all__ = ["list_changes", "list_waiting_papers", "mark_in_step"]

# EOF
