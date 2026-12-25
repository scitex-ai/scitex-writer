#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_tex_text.py

"""Plain text as LaTeX."""

from __future__ import annotations

__all__ = ["ESCAPES", "escape"]

ESCAPES = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "%": r"\%",
    "_": r"\_",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    "\u00a0": "~",
    "\u00ad": r"\-",
}


def escape(text: str) -> str:
    """``text`` as LaTeX that prints the same characters."""
    return "".join(ESCAPES.get(ch, ch) for ch in text)


# EOF
