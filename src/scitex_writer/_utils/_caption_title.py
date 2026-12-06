#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_caption_title.py

r"""The title of a figure/table caption, as plain text for ``\pdfbookmark``.

Every float gets ``\pdfbookmark[2]{Table N --- <title>}{...}``. The title was
taken with ``\textbf\{([^}]*)\}`` (Python, sed and a bash regex alike), which
stops at the FIRST ``}``. A title holding a command --
``\textbf{Inference on one H100 (\texttt{node\_q}).}`` -- was cut inside the
nested group, so the bookmark argument had one ``{`` too many, LaTeX scanned to
the end of the file ("Runaway argument? File ended while scanning use of
\pdfbookmark") and no PDF was produced.

Here the group is read by brace BALANCING, and the bookmark gets plain text:
markup is dropped (a PDF outline cannot show it anyway), unescaped braces and
math shifts are removed, so the argument is always balanced.
"""

from __future__ import annotations

import re
from typing import Optional

_TEXTBF_OPEN = re.compile(r"\\textbf\s*\{")
_CAPTION_OPEN = re.compile(r"\\caption\s*(?:\[[^\]]*\])?\s*\{")
_COMMAND = re.compile(r"\\[A-Za-z]+\*?\s*(?:\[[^\]]*\])?")
_UNESCAPED_BRACE = re.compile(r"(?<!\\)[{}]")
_UNESCAPED_DOLLAR = re.compile(r"(?<!\\)\$")


def balanced_group(text: str, start: int) -> Optional[str]:
    """Contents of the brace group whose ``{`` sits just before ``start``.

    Escaped braces (``\\{``, ``\\}``) do not count. ``None`` when the group is
    never closed.
    """
    depth = 1
    i = start
    while i < len(text):
        char = text[i]
        if char == "\\":
            i += 2
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return text[start:i]
        i += 1
    return None


def plain_bookmark_text(tex: str) -> str:
    r"""``tex`` without markup: safe, balanced text for a ``\pdfbookmark``.

    Command names are dropped and their arguments kept
    (``\texttt{node\_q}`` -> ``node\_q``); ``\\`` and ``~`` become spaces;
    unescaped braces and ``$`` are removed. Escaped specials (``\_``, ``\%``,
    ``\&``) stay escaped, which is what ``\pdfbookmark`` expects.
    """
    text = tex.replace("\\\\", " ").replace("~", " ")
    text = _COMMAND.sub("", text)
    text = _UNESCAPED_BRACE.sub("", text)
    text = _UNESCAPED_DOLLAR.sub("", text)
    return re.sub(r"\s+", " ", text).strip()


def caption_title(caption: Optional[str]) -> str:
    r"""The caption's title as plain bookmark text ('' when it has none).

    Prefers the ``\textbf{...}`` title (the template's shape), else the
    ``\caption{...}`` text up to its first period. Trailing periods are
    stripped.
    """
    if not caption:
        return ""
    raw = None
    match = _TEXTBF_OPEN.search(caption)
    if match:
        raw = balanced_group(caption, match.end())
    if raw is None:
        match = _CAPTION_OPEN.search(caption)
        body = balanced_group(caption, match.end()) if match else None
        raw = body.split(".", 1)[0] if body and "." in body else None
    if not raw:
        return ""
    return plain_bookmark_text(raw).rstrip(".").strip()


__all__ = ["balanced_group", "caption_title", "plain_bookmark_text"]

# EOF
