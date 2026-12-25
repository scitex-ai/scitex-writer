#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/cleanup.py

"""Cleanup functions.

Usage::

    import scitex_writer as sw
    result = sw.cleanup.run("./my-paper", doc_type="manuscript")

Moves the files LaTeX wrote beside the PDF (``<doc_type>.aux``, ``.log``, ...)
into the project's ``doc_log_dir``. Deletes nothing: files that look like old
copies (``*bak*``, ``#*#``, ``*_v*.tex``) are the author's, stay, and are named in
``left_in_place``.
Pure-Python port of ``scripts/shell/modules/cleanup.sh``.
"""

from typing import Literal as _Literal

from ._mcp.handlers._cleanup import clean as _clean

try:
    from scitex_dev.decorators import supports_return_as as _supports_return_as
except ImportError:  # scitex_dev optional -- degrade to a no-op decorator

    def _supports_return_as(fn):
        return fn


@_supports_return_as
def run(
    project_dir: str,
    doc_type: _Literal["manuscript", "supplementary", "revision"] = "manuscript",
    dry_run: bool = False,
) -> dict:
    """Sweep LaTeX build artefacts for ``doc_type`` and return per-category counts.

    When ``dry_run`` is True nothing is moved -- the count reports what WOULD
    happen. Returns ``{success, aux_moved, left_in_place, log_dir, dry_run,
    error}`` (and the old ``*_removed`` counts, always 0: nothing is deleted).
    """
    return _clean(project_dir, doc_type, dry_run)


__all__ = ["run"]

# EOF
