#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_paper_authors.py

r"""The authors of a paper, written the way the writer's document class reads them.

Every class has its own commands for names and institutions. Read are:

* elsarticle (the writer's own class): kept word for word;
* article: ``\author{A \\ Place \and B}``, with ``\thanks``;
* authblk: ``\author[1]{A}`` and ``\affil[1]{Place}``;
* REVTeX and most journal classes: ``\author{A}`` followed by
  ``\affiliation{Place}`` or ``\address{Place}``;
* LNCS: ``\author{A\inst{1} \and B}`` with ``\institute{Place \and Place}``;
* IEEEtran: ``\IEEEauthorblockN{A}`` and ``\IEEEauthorblockA{Place}``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from ._tex_scan import commands, cut, mask, plain

__all__ = ["AUTHOR_COMMANDS", "Authors", "read_authors"]

_PLACES = ("affil", "affiliation", "address")
_ELSARTICLE = ("ead", "cortext", "fntext", "tnotetext")
#: What belongs to the title page and is taken out of the running text.
AUTHOR_COMMANDS = ("author", *_PLACES, *_ELSARTICLE, "institute", "email")

_AND = re.compile(r"\\(?:and|And|AND)(?![A-Za-z])")
_LINE_END = re.compile(r"\\\\\*?(?:\[[^\]]*\])?|\\newline(?![A-Za-z])")


@dataclass
class _Author:
    name: str
    places: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    email: str = ""


@dataclass
class Authors:
    """``tex`` for ``authors.tex``, and the names as a person reads them."""

    tex: str = ""
    names: list = field(default_factory=list)


def _tidy(tex: str) -> str:
    return " ".join(tex.split()).strip(" ,")


def _uncommented(text: str) -> str:
    return "\n".join(line.rstrip() for line in mask(text).splitlines()).strip()


def _taken_out(text: str, name: str) -> tuple:
    r"""``(text without \name{...}, what stood in the braces)``."""
    found = list(commands(text, [name]))
    inside = [text[slice(*command.argument)] for command in found]
    return cut(text, [(c.start, c.end) for c in found]), inside


class _Reader:
    def __init__(self) -> None:
        self.authors: list = []
        self.by_mark: dict = {}
        self.waiting: list = []  # authors whose institution has not come yet
        self.last_was_place = False

    def _add(self, name: str, marks: list, lines: list) -> None:
        name, notes = _taken_out(name, "thanks")
        name, footnotes = _taken_out(name, "footnote")
        name, inst = _taken_out(name, "inst")
        name = _tidy(name)
        if not name:
            return
        author = _Author(name, notes=[_tidy(n) for n in notes + footnotes])
        author.places += [("mark", m.strip()) for m in marks if m.strip()]
        for one in inst:
            author.places += [("mark", m.strip()) for m in one.split(",")]
        place = ", ".join(filter(None, map(_tidy, lines)))
        if place:
            author.places.append(("text", place))
        if self.last_was_place:
            self.waiting = []
        self.last_was_place = False
        self.authors.append(author)
        self.waiting.append(author)

    def author(self, value: str, option: str) -> None:
        blocks = list(commands(value, ["IEEEauthorblockN", "IEEEauthorblockA"]))
        for block in blocks:
            inside = value[slice(*block.argument)]
            if block.name == "IEEEauthorblockN":
                for name in _AND.split(inside):
                    self._add(name, [], [])
            else:
                self.place(", ".join(map(_tidy, _LINE_END.split(inside))), "")
        if blocks:
            return
        for one in _AND.split(value):
            name, *lines = _LINE_END.split(one)
            self._add(name, option.split(","), lines)

    def place(self, value: str, option: str) -> None:
        value = ", ".join(filter(None, map(_tidy, _LINE_END.split(value))))
        if option.strip():
            self.by_mark[option.strip()] = value
            return
        self.last_was_place = True
        for author in self.waiting:
            author.places.append(("text", value))

    def institutes(self, value: str) -> None:
        for number, one in enumerate(_AND.split(value), start=1):
            one, _emails = _taken_out(one, "email")
            self.place(one, str(number))
        if len(self.by_mark) == 1:  # one institution needs no numbers
            for author in self.authors:
                author.places = author.places or [("mark", "1")]

    def email(self, value: str) -> None:
        if self.authors:
            self.authors[-1].email = _tidy(value)

    def written(self) -> str:
        places: list = []
        notes: list = []
        lines = []
        for author in self.authors:
            marks = []
            for kind, value in author.places:
                place = self.by_mark.get(value) if kind == "mark" else value
                if not place:
                    continue
                if place not in places:
                    places.append(place)
                marks.append(str(places.index(place) + 1))
            name = author.name
            own = author.notes + ([f"Email: {author.email}"] if author.email else [])
            for note in own:
                notes.append(note)
                name += rf"\fnref{{fn{len(notes)}}}"
            option = f"[{','.join(dict.fromkeys(marks))}]" if marks else ""
            lines.append(rf"\author{option}{{{name}}}")
        lines += [rf"\address[{n}]{{{place}}}" for n, place in enumerate(places, 1)]
        lines += [rf"\fntext[fn{n}]{{{note}}}" for n, note in enumerate(notes, 1)]
        return "\n".join(lines)


def read_authors(text: str, document_class: str) -> Authors:
    """The authors named anywhere in ``text``."""
    text = mask(text)
    found = list(commands(text, AUTHOR_COMMANDS))
    reader = _Reader()
    for command in found:
        value = text[slice(*command.argument)]
        option = text[slice(*command.option)] if command.option else ""
        if command.name == "author":
            reader.author(value, option)
        elif command.name in _PLACES:
            reader.place(value, option)
        elif command.name == "institute":
            reader.institutes(value)
        elif command.name in ("email", "ead"):
            reader.email(value)
    names = [plain(author.name) for author in reader.authors]
    if not names:
        return Authors()
    if document_class == "elsarticle":
        kept = "\n".join(_uncommented(text[c.start : c.end]) for c in found)
        return Authors(kept, names)
    return Authors(reader.written(), names)


# EOF
