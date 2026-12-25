#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_word_paper.py

r"""A Word manuscript as a :class:`~._paper.Paper`.

Word knows headings and paragraphs, not "authors" or "abstract". Those are
recognised by where they stand and how they begin. What is recognised goes
into its own file; the rest stays in the text, in the order of the document.
"""

from __future__ import annotations

import re
from pathlib import Path

from ._paper import PICTURES, Note, Paper, listed
from ._paper_sections import is_known_heading, split_sections
from ._tex_scan import plain
from ._word_authors import read_word_authors
from ._word_document import Paragraph, Table, read_word
from ._word_floats import (
    Caption,
    figure_tex,
    linked_mentions,
    read_caption,
    table_tex,
)
from ._word_references import References, read_entries
from ._zip_files import ZipRefused

__all__ = ["REFERENCES_FILE", "read_word_paper"]

REFERENCES_FILE = "references_of_the_paper.bib"

_ABSTRACT = re.compile(r"abstract|summary|要旨|抄録|概要|要約", re.I)
_REFERENCES = re.compile(
    r"references?|bibliography|(?:literature|works) cited|(?:参考|引用)?文献(?:一覧)?",
    re.I,
)
_KEYWORDS = re.compile(
    r"(?:\\text(?:bf|it)\{)*\s*(?:key ?words?|キーワード)[\s}]*[:：][\s}]*", re.I
)
_HEADING_NUMBER = re.compile(r"^(?:\d+(?:\.\d+)*[.．、)]?|[IVX]+\.)[\s　]+")

#: What a Word document loses -> the note about it.
_LOST = {
    "drawings": "word_drawings",
    "pictures": "word_pictures",
    "equations": "word_equations",
    "symbols": "word_symbols",
    "tables_in_tables": "word_tables",
    "text_boxes": "word_text_boxes",
    "changes": "word_changes",
    "comments": "word_comments",
}


def _is_text(block) -> bool:
    return isinstance(block, Paragraph) and bool(block.tex)


def _is_heading(block) -> bool:
    return _is_text(block) and bool(block.level)


def _heading(block: Paragraph) -> str:
    return _HEADING_NUMBER.sub("", plain(block.tex)).strip(" :：.　")


def _find_typed_headings(blocks: list) -> None:
    """In a document without heading styles: a known heading in its own line."""
    if any(map(_is_heading, blocks)):
        return
    for block in blocks:
        if not _is_text(block) or block.level is not None:
            continue
        name = _heading(block)
        if len(name) <= 60 and (
            is_known_heading(name)
            or _ABSTRACT.fullmatch(name)
            or _REFERENCES.fullmatch(name)
        ):
            block.level, block.item, block.tex = 1, None, name


def _take_part(blocks: list, wanted: re.Pattern) -> list:
    """Cut the part below the heading ``wanted`` out of ``blocks``."""
    for at, block in enumerate(blocks):
        if _is_heading(block) and wanted.fullmatch(_heading(block)):
            end = at + 1
            while end < len(blocks) and not (
                _is_heading(blocks[end]) and blocks[end].level <= block.level
            ):
                end += 1
            taken = blocks[at + 1 : end]
            del blocks[at:end]
            return taken
    return []


def _take_front(blocks: list, paper: Paper) -> None:
    """Title and authors, from the start of the document."""
    title = next((b for b in blocks if _is_text(b) and b.level == 0), None)
    if title is None and blocks and _is_text(blocks[0]) and not blocks[0].level:
        if len(plain(blocks[0].tex)) <= 300:
            title = blocks[0]
            paper.notes.append(Note("title_first_line"))
    if title is None:
        paper.notes += [Note("title_missing"), Note("authors_missing")]
        return
    written = " ".join(title.tex.replace(r"\\", " ").split())
    bold = re.fullmatch(r"\\textbf\{([^{}]*)\}", written)
    paper.title = bold[1] if bold else written
    at = blocks.index(title)
    end, lines = at + 1, []
    while end < len(blocks):
        block = blocks[end]
        if (
            not _is_text(block)
            or block.level is not None
            or block.pictures
            or len(plain(block.tex)) > 400
            or _KEYWORDS.match(block.tex)
        ):
            break
        lines += [line for line in block.tex.split(r"\\") if line.strip()]
        end += 1
    del blocks[at:end]
    paper.authors = read_word_authors(lines)
    names = listed(paper.authors.names)
    paper.notes.append(
        Note("authors_check", names) if names else Note("authors_missing")
    )


def _take_keywords(blocks: list, paper: Paper) -> None:
    for block in blocks:
        if _is_text(block) and (match := _KEYWORDS.match(block.tex)):
            words = re.split(r"[,，、;；]", plain(block.tex[match.end() :]))
            paper.keywords = [w.strip(" .。　") for w in words if w.strip(" .。　")]
            blocks.remove(block)
            return


class _Body:
    """The blocks as ``(is running text, LaTeX)``, floats with their captions."""

    def __init__(self, blocks: list, files: dict):
        self.blocks, self.files = blocks, files
        self.top = min((b.level for b in blocks if _is_heading(b)), default=1)
        #: Numbers of the tables and figures that have a caption.
        self.numbers: dict = {"tab": set(), "fig": set()}
        self.used: set = set()  # places of blocks that are part of a float
        self.lists: list = []
        self.parts: list = []
        floats = {at: self._float(at) for at in range(len(blocks))}
        for at, block in enumerate(blocks):
            if at not in self.used and _is_text(block):
                self._text(block)
            if floats[at]:
                self._close(0)
                self.parts.append((False, floats[at]))
        self._close(0)

    def _caption(self, first: int, last: int, figure: bool) -> Caption:
        """The caption beside a float: above a table, below a figure."""
        places = (last + 1, first - 1) if figure else (first - 1, last + 1)
        for at in places:
            if not 0 <= at < len(self.blocks) or at in self.used:
                continue
            block = self.blocks[at]
            if _is_text(block) and block.level is None and not block.pictures:
                if found := read_caption(block.tex, figure):
                    self.used.add(at)
                    self.numbers["fig" if figure else "tab"].add(found.number)
                    return found
        return Caption()

    def _float(self, at: int) -> str:
        block = self.blocks[at]
        if isinstance(block, Table):
            return (
                table_tex(block.rows, self._caption(at, at, False))
                if block.rows
                else ""
            )
        if not block.pictures or at in self.used:
            return ""
        last, pictures = at, list(block.pictures)
        while last + 1 < len(self.blocks):
            following = self.blocks[last + 1]
            if isinstance(following, Table) or following.tex or not following.pictures:
                break
            last += 1
            self.used.add(last)
            pictures += following.pictures
        named = []
        for picture in pictures:
            number, ending = len(self.files) + 1, picture.file.suffix.lower()
            name = f"figures/word_picture_{number}{ending}"
            self.files[name] = picture.file
            if ending in PICTURES:
                named.append((name, picture.width))
        return figure_tex(named, self._caption(at, last, True)) if named else ""

    def _close(self, depth: int) -> None:
        while len(self.lists) > depth:
            self.parts.append((False, rf"\end{{{self.lists.pop()}}}"))

    def _text(self, block: Paragraph) -> None:
        if block.item is None:
            self._close(0)
        if block.level:
            depth = min(block.level - self.top, 2)
            name = _HEADING_NUMBER.sub("", block.tex)
            self.parts.append((True, rf"\{'sub' * depth}section{{{name}}}"))
        elif block.item is None:
            self.parts.append((True, block.tex))
        else:
            kind, depth = block.item[0], min(block.item[1], 3)
            self._close(depth + 1)
            while len(self.lists) <= depth:
                self.lists.append(kind)
                self.parts.append((False, rf"\begin{{{kind}}}"))
            lead = "{}" if block.tex.startswith("[") else ""
            self.parts.append((True, rf"\item {lead}{block.tex}"))


def _read_references(blocks: list, paper: Paper) -> References:
    references = References(read_entries([b.tex for b in blocks if _is_text(b)]))
    if references.entries:
        paper.bibliographies[REFERENCES_FILE] = references.bib()
        paper.notes.append(Note("references_written", REFERENCES_FILE))
    return references


def read_word_paper(source, folder: Path, name: str = "") -> Paper:
    """The paper in ``source``, unpacked below the empty ``folder``.

    Raises :class:`ZipRefused`.
    """
    document = read_word(source, folder)
    blocks = document.blocks
    if not blocks:
        raise ZipRefused("word_empty")
    paper = Paper(main=name)
    paper.notes.append(Note("layout_word"))
    _find_typed_headings(blocks)
    abstract = _take_part(blocks, _ABSTRACT)
    references = _read_references(_take_part(blocks, _REFERENCES), paper)
    _take_front(blocks, paper)
    _take_keywords(abstract, paper)
    if not paper.keywords:
        _take_keywords(blocks, paper)
    if not abstract:
        paper.notes.append(Note("abstract_missing"))

    summary, body = _Body(abstract, paper.files), _Body(blocks, paper.files)
    parts = [*summary.parts, *body.parts]
    linked = references.linked([tex if running else "" for running, tex in parts])
    numbers = {k: summary.numbers[k] | body.numbers[k] for k in body.numbers}
    texts = [
        linked_mentions(new, numbers) if running else tex
        for (running, tex), new in zip(parts, linked)
    ]
    paper.abstract = "\n\n".join(texts[: len(summary.parts)])
    text = "\n\n".join(texts[len(summary.parts) :])
    if references.places:
        paper.notes.append(Note("citations_check", "; ".join(references.places)))
    if references.kept:
        paper.notes.append(Note("brackets_kept", "; ".join(references.kept)))
    if silent := references.not_cited():
        text += "\n\n\\nocite{" + ",".join(silent.values()) + "}"
        paper.notes.append(Note("references_not_cited", listed(map(str, silent))))
    paper.sections = split_sections(text)

    unprintable = [n for n in paper.files if Path(n).suffix not in PICTURES]
    if unprintable:
        paper.notes.append(Note("picture_format", listed(unprintable)))
    paper.notes += [
        Note(code, str(document.lost[kind]))
        for kind, code in _LOST.items()
        if kind in document.lost
    ]
    paper.notes += [
        Note("section_placed", heading, f"{place}.tex")
        for heading, place in paper.sections.placed
    ]
    return paper


# EOF
