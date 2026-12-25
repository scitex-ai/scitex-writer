#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_word_floats.py

r"""Tables and pictures of a Word paper as LaTeX, with their captions.

Word does not tie a caption to its table. A paragraph right beside it that
begins with "Table 1" or "表 1" is the caption; "Table 1 shows ..." is a
sentence and stays in the text.
"""

from __future__ import annotations

import re
from typing import NamedTuple, Optional

from ._tex_scan import plain

__all__ = ["Caption", "figure_tex", "linked_mentions", "read_caption", "table_tex"]

_CAPTION = re.compile(
    r"(?P<opened>(?:\\text(?:bf|it)\{)*)"
    r"(?P<kind>tables?|tab\.|表|figures?|fig\.|図)[\s　~]*(?P<number>\d+)(?P<rest>.*)",
    re.I | re.DOTALL,
)
_SEPARATOR = re.compile(r"[\s　~]*[.．:：|｜–—-]*[\s　~]*")
_SENTENCE = re.compile(
    r"(?:shows?|gives?|lists?|presents?|summari[sz]es?|and|に|は|を|の|から|で|と|が)(?![a-z])"
)
_MENTION = re.compile(
    r"(?P<word>\b(?:Tables?|Tab\.|Figures?|Figs?\.)|表|図)[\s　~]*(?P<number>\d+)"
)
#: Characters a table may be wide before its columns have to wrap.
_FITS = 84


class Caption(NamedTuple):
    text: str = ""
    #: The number it has in the Word file; "" without a caption.
    number: str = ""


def read_caption(tex: str, figure: bool) -> Optional[Caption]:
    """The caption in the paragraph ``tex``, or ``None`` when it is none."""
    match = _CAPTION.match(tex)
    if not match or match["kind"].lower().startswith(("fig", "図")) != figure:
        return None
    head = _SEPARATOR.match(match["rest"])
    text = match["rest"][head.end() :]
    if match["opened"]:  # "\textbf{Table 1.} Steps": the format ends with it
        inside, brace, behind = text.partition("}")
        if not brace or "{" in inside or match["opened"].count("{") > 1:
            return None
        text = (
            inside + _SEPARATOR.sub("", behind, count=1)
            if not inside
            else inside + behind
        )
    elif text and not head[0]:
        return None  # "図1a"
    return None if _SENTENCE.match(text) else Caption(text.strip(), match["number"])


def linked_mentions(tex: str, numbers: dict) -> str:
    r"""``Table 1`` as ``Table~\ref{tab:1}``, for the captions in ``numbers``."""

    def linked(match: re.Match) -> str:
        kind = "tab" if match["word"][0] in "T表" else "fig"
        if match["number"] not in numbers[kind]:
            return match[0]
        return rf"{match['word']}~\ref{{{kind}:{match['number']}}}"

    return _MENTION.sub(linked, tex)


def _float(kind: str, short: str, caption: Caption, content: list, above: bool) -> str:
    title = [rf"\caption{{{caption.text}}}"] if caption.number else []
    title += [rf"\label{{{short}:{caption.number}}}"] if caption.number else []
    inside = [*title, *content] if above else [*content, *title]
    return "\n".join(
        [rf"\begin{{{kind}}}[htbp]", r"\centering", *inside, rf"\end{{{kind}}}"]
    )


def _width(text: str) -> int:
    return sum(2 if ord(ch) > 0x2E7F else 1 for ch in plain(text))


def table_tex(rows: list, caption: Caption) -> str:
    """``rows`` of ``(text, columns)`` as a table; the first row is its head."""
    count = max(sum(span for _text, span in row) for row in rows)
    widths = [0] * count
    lines = []
    for index, row in enumerate(rows):
        cells, at = [], 0
        for text, span in row:
            if span > 1:
                cells.append(rf"\multicolumn{{{span}}}{{l}}{{{text}}}")
            else:
                widths[at] = max(widths[at], _width(text))
                # "\\ [0.5]" would be a length, "[" opens an option.
                cells.append("{}" + text if text.startswith(("[", "*")) else text)
            at += span
        lines.append("  " + " & ".join(cells) + r" \\")
        if index == 0 and len(rows) > 1:
            lines.append(r"  \midrule")
    if sum(widths) + 2 * count <= _FITS:
        begin, end = rf"\begin{{tabular}}{{{'l' * count}}}", r"\end{tabular}"
    else:
        begin = rf"\begin{{tabularx}}{{\linewidth}}{{{'X' * count}}}"
        end = r"\end{tabularx}"
    content = [begin, r"  \toprule", *lines, r"  \bottomrule", end]
    return _float("table", "tab", caption, content, above=True)


def figure_tex(pictures: list, caption: Caption) -> str:
    """``pictures``: ``(path in the project, share of the text's width)``."""
    content = [
        rf"\includegraphics[width={width:.2f}\linewidth]{{{name}}}"
        for name, width in pictures
    ]
    return _float("figure", "fig", caption, content, above=False)


# EOF
