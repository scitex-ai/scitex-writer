#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_unwritten_caption.py

r"""A caption the Writer wrote itself is not printed as the author's.

A picture without a caption file gets one that says "FIGURE TITLE HERE", and a
figure taken over from the project gets "Replace with your figure legend.
Image added from ...". The template's examples say "Replace with your figure
title", also when only the picture was replaced. All ask the author to write. Until somebody does, the
PDF shows the figure with its number, and its own title if it has one.
"""

from __future__ import annotations

import re

_ASKS_FOR_ALL = re.compile(
    r"\\caption\{\\textbf\{(?:FIGURE|TABLE) TITLE HERE\}\\\\\s*\\smallskip\s*"
    r"(?:FIGURE LEGEND|TABLE CAPTION) HERE\."
    r"(?:\s*Edit this caption at \\(?:url|texttt)\{[^{}]*\}\.)?\s*\}"
)
_ASKS_FOR_LEGEND = re.compile(
    r"\\\\\s*\\smallskip\s*Replace with your figure legend\."
    r" Image added from \\texttt\{(?:\\.|[^{}\\])*\}"
    r"(?: \(recipe \\texttt\{(?:\\.|[^{}\\])*\}\))?\.\s*(?=\})"
)
_SAMPLE_LEGEND = re.compile(
    r"\\\\\s*\\smallskip\s*Replace with your (?:figure|table) legend text\."
    r"(?:\s*Edit this caption at \\(?:url|texttt)\{(?:\\.|[^{}\\])*\}\.)?\s*(?=\})"
)
_SAMPLE_TITLE = re.compile(
    r"(\\caption\{)\\textbf\{Replace with your (?:figure|table) title\.\}"
    r"(?:\\\\\s*\\smallskip\s*)?"
)
_SAMPLE_CAPTION = re.compile(
    r"(\\caption\{)Replace with your (?:supplementary )?(?:figure|table) caption\."
    r"\s*(?=\})"
)


def without_placeholder(caption: str) -> str:
    """``caption`` without the words that only ask the author to write one."""
    caption = _SAMPLE_LEGEND.sub("", caption)
    caption = _SAMPLE_TITLE.sub(r"\1", caption)
    caption = _SAMPLE_CAPTION.sub(r"\1", caption)
    caption = _ASKS_FOR_ALL.sub(lambda _: r"\caption{}", caption)
    return _ASKS_FOR_LEGEND.sub("", caption)


__all__ = ["without_placeholder"]

# EOF
