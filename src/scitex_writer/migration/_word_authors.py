#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_word_authors.py

r"""Names and institutions out of the lines below the title of a Word paper.

"A. Name¹, B. Name² / ¹First hospital / ²Second hospital" and the same in one
line. A raised number behind a name points to the institution it stands in
front of. An e-mail line becomes the note at the corresponding author.
"""

from __future__ import annotations

import re

from ._paper_authors import Authors
from ._tex_scan import plain

__all__ = ["read_word_authors"]

_RAISED = "⁰¹²³⁴⁵⁶⁷⁸⁹"
_DIGITS = str.maketrans(_RAISED, "0123456789")
_MARK = re.compile(
    rf"\\textsuperscript\{{([^{{}}]*)\}}|([{_RAISED}]+(?:[,，][{_RAISED}]+)*)|([*＊†‡§¶])"
)
_APART = re.compile(r"\s*(?:[,，、;；・]|\band\b|\\&)\s*")
_CONTACT = re.compile(r"@|correspond|責任著者|連絡先", re.I)
_EDGES = " \t　,，、;；"


def _marked(line: str) -> list:
    """``[(text, marks behind it)]``; the last text has none."""
    parts, at = [], 0
    for match in _MARK.finditer(line):
        written = next(filter(None, match.groups()), "").translate(_DIGITS)
        marks = [mark for mark in re.split(r"[,，\s]+", written) if mark]
        between = line[at : match.start()]
        if parts and not between.strip(_EDGES) and "　" not in between:
            parts[-1][1].extend(marks)
        else:
            parts.append((between, marks))
        at = match.end()
    if line[at:].strip(_EDGES):
        parts.append((line[at:], []))
    return parts


class _Reader:
    def __init__(self):
        self.names: list = []  # [name, marks]
        self.places: dict = {}  # mark -> institution
        self.plain: list = []  # lines without a mark
        self.contact: list = []

    def line(self, line: str) -> None:
        if self.names:
            if _CONTACT.search(line):
                self.contact.append(_MARK.sub("", line).strip(_EDGES))
                return
            # "1 First hospital", "1) First hospital": the number is a mark.
            if number := re.match(r"(\d{1,2})[.)）]?[\s　]+(?=\D)", line):
                line = rf"\textsuperscript{{{number[1]}}}{line[number.end() :]}"
        parts = _marked(line)
        if self.names and not any(marks for _text, marks in parts):
            self.plain.append(line.strip(_EDGES))
            return
        waiting: list = []  # marks that stand in front of an institution
        for text, marks in parts:
            text = text.strip(_EDGES)
            if not text:
                waiting = marks
            elif waiting:
                self.places.update(dict.fromkeys(waiting, text))
                waiting = marks
            else:
                found = [" ".join(n.split()) for n in _APART.split(text) if n.strip()]
                self.names += [[name, []] for name in found]
                self.names[-1][1] += marks

    def authors(self) -> Authors:
        if not self.names:
            return Authors()
        marks, tex = list(self.places), []
        places = list(self.places.values()) or self.plain
        for name, own in self.names:
            numbers = [str(marks.index(m) + 1) for m in own if m in marks]
            if not marks and len(places) == 1:
                numbers = ["1"]
            option = f"[{','.join(numbers)}]" if numbers else ""
            starred = any(mark not in marks for mark in own)
            note = r"\corref{cor1}" if starred and self.contact else ""
            tex.append(rf"\author{option}{{{name}{note}}}")
        tex += [rf"\address[{n}]{{{place}}}" for n, place in enumerate(places, 1)]
        notes = self.contact + (self.plain if marks else [])
        if notes:
            tex.append(rf"\cortext[cor1]{{{' '.join(notes)}}}")
        return Authors("\n".join(tex), [plain(name) for name, _marks in self.names])


def read_word_authors(lines: list) -> Authors:
    """``lines``: the text between the title and the first heading, as LaTeX."""
    reader = _Reader()
    for line in lines:
        reader.line(line)
    return reader.authors()


# EOF
