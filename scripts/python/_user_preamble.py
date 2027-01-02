#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_user_preamble.py
# Purpose: The author's own commands and packages, 00_shared/preamble.tex.

r"""``00_shared/preamble.tex``: what the author's text needs of the preamble.

An optional file. It is put right before ``\begin{document}``, after everything
the writer loads itself, in the full compile and in the preview of a section.
"""

import re
from pathlib import Path

import _confine_rule

USER_PREAMBLE = "00_shared/preamble.tex"
SENTINEL = "% The author's preamble (00_shared/preamble.tex)"

_BEGIN_DOCUMENT = re.compile(r"(?m)^[ \t]*\\begin\{document\}")


def user_preamble(workspace: Path, read_text=None) -> str:
    """The text to put before ``\\begin{document}``; empty without the file."""
    path = Path(workspace) / USER_PREAMBLE
    if not path.is_file():
        return ""
    rule = _confine_rule.load()
    if rule.outside_target(path, rule.confinement_root(workspace)):
        return ""
    if read_text is None:
        contents = path.read_text(encoding="utf-8")
    else:
        contents = read_text(path)
    return f"{SENTINEL}\n{contents}\n"


def inject_user_preamble(document: str, workspace: Path) -> str:
    """``document`` with the author's preamble, once."""
    extra = user_preamble(workspace)
    if not extra or SENTINEL in document:
        return document
    return _BEGIN_DOCUMENT.sub(lambda m: extra + m[0], document, count=1)


# EOF
