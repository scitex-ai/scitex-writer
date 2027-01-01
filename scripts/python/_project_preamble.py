#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_project_preamble.py
# Purpose: The preamble a full compile of a project document uses, as text,
#          for a section preview (tex_snippet2full.py --project-root).

r"""The project's own preamble, flattened, for previewing one section.

A section is written against its document's preamble: ``<doc>/base.tex`` up
to ``\begin{document}`` (document class, packages and every writer macro --
``\noclaim``, ``\clewval``, ``\vclaim``, ...). A preview that wraps the
section in any other preamble fails on the first writer macro it uses.

The preamble is flattened by the same ``expand_inputs`` the full compile
uses, so every ``\input`` is inlined from the project and the preview's TeX
run, confined to its private directory, reads nothing outside it.
"""

import os
import re
from pathlib import Path

from _expand_inputs import expand_inputs
from _user_preamble import user_preamble

#: Documents a section can belong to, by their directory in the workspace.
DOCUMENT_DIRS = ("01_manuscript", "02_supplementary", "03_revision")

_BEGIN_DOCUMENT = re.compile(r"(?m)^[ \t]*\\begin\{document\}")


class PreambleUnavailable(RuntimeError):
    """The project's preamble cannot be built (no base.tex, missing style)."""


def project_preamble(project_root: Path, document: str = "01_manuscript", consider=None, read_text=None) -> str:
    r"""Return ``<document>/base.tex`` before ``\begin{document}``, inlined.

    Raises :class:`PreambleUnavailable` when the document has no base.tex,
    a preamble style input is missing, or base.tex has no document body.
    """
    if document not in DOCUMENT_DIRS:
        raise PreambleUnavailable(f"not a writer document: {document}")
    root = Path(project_root).resolve()
    base = root / document / "base.tex"
    if not base.is_file():
        raise PreambleUnavailable(f"no {document}/base.tex in {root}")
    previous = Path.cwd()
    # ./-prefixed inputs are relative to the project root, as in a compile.
    os.chdir(root)
    try:
        flattened = expand_inputs(base, consider=consider, read_text=read_text)
    finally:
        os.chdir(previous)
    match = _BEGIN_DOCUMENT.search(flattened)
    preamble = flattened[: match.start()] if match else flattened
    # Only what this preamble lacks: a mistyped \input in Methods must not stop
    # the preview of the Introduction.
    errors = re.findall(r"(?m)^% FATAL: (.*)", preamble)
    if errors:
        raise PreambleUnavailable("; ".join(errors))
    if match is None:
        raise PreambleUnavailable(f"{document}/base.tex has no \\begin{{document}}")
    return preamble + user_preamble(root, read_text=read_text)


__all__ = ["DOCUMENT_DIRS", "PreambleUnavailable", "project_preamble"]

# EOF
