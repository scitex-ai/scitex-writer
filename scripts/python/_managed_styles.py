#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_managed_styles.py
# Purpose: Compile writer-managed style files from the installed engine, never
#          from a stale project copy.

r"""Writer-managed style files are compiled as the installed writer ships them.

A project's ``00_shared/latex_styles`` is copied from the template when the
project is created and refreshed only by ``scitex-writer update-project``;
``pip install -U scitex-writer`` does not touch it. Most of those files are
the author's to adapt (fonts, columns, bibliography style). A few are the
writer's own machinery, whose macros print claim values and provenance marks:
:data:`MANAGED_STYLES`. A stale copy of one of them compiles without any
error and prints WRONG NUMBERS: a project vendored before the 2.52.2 fix of
``\clewval`` inside ``\sclaim`` printed "AUC rose from 0.74 to 0.74" for
0.68 -> 0.77.

So when the flattener inlines one of these files, :func:`managed_content`
compares the project copy with the engine's copy (``scripts/tex/<file>``, a
byte-identical copy of the template file; a test enforces it). When they
differ, the engine's copy is compiled and a warning names the file and the
command that refreshes it. The project copy is never edited by the compile.
"""

from __future__ import annotations

import sys
from pathlib import Path

from _engine_macros import engine_style_dir

#: Style files that are the writer's machinery, not the author's styling.
MANAGED_STYLES = ("clew_presentation.tex", "noclaim.tex", "sclaim.tex")

#: How the author refreshes the project copies.
UPDATE_COMMAND = "scitex-writer update-project --yes"

#: Files already reported in this process (one warning per file).
_reported: set = set()


def _normalized(text: str) -> str:
    """Line endings and trailing whitespace do not count as a difference."""
    return "\n".join(
        line.rstrip() for line in text.replace("\r\n", "\n").split("\n")
    ).strip()


def is_managed(path: Path) -> bool:
    """True for a writer-managed file under a ``latex_styles`` directory."""
    return path.name in MANAGED_STYLES and "latex_styles" in path.parts


def managed_content(path: Path, content: str, style_dir: Path | None = None) -> str:
    """The text to compile for ``path`` (whose project text is ``content``).

    ``content`` itself unless ``path`` is a writer-managed style file whose
    project copy differs from the engine's; then the engine's copy, with a
    warning on stderr naming the stale file and :data:`UPDATE_COMMAND`.
    """
    if not is_managed(path):
        return content
    engine = (style_dir or engine_style_dir()) / path.name
    if not engine.is_file():
        return content
    installed = engine.read_text(encoding="utf-8")
    if _normalized(installed) == _normalized(content):
        return content
    shown = "/".join(path.parts[-3:])
    if shown not in _reported:
        _reported.add(shown)
        print(
            f"WARN: {shown} is an outdated copy of a writer-managed file: it "
            "differs from the one this scitex-writer installs. Compiling with "
            "the installed version (an outdated copy can print wrong claim "
            f"values). Refresh the project copy: {UPDATE_COMMAND} (add --force "
            "if it refuses because of uncommitted changes).",
            file=sys.stderr,
        )
    return (
        f"%% {path.name}: the installed scitex-writer's copy, compiled in place "
        f"of this project's outdated one ({UPDATE_COMMAND} refreshes it)\n" + installed
    )


__all__ = ["MANAGED_STYLES", "UPDATE_COMMAND", "is_managed", "managed_content"]

# EOF
