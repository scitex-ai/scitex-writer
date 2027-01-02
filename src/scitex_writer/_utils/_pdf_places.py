#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_pdf_places.py

r"""On which page of its PDF each section of a paper begins.

The PDF carries its own list of headings (``hyperref`` writes it, and the
``\pdfbookmark`` of the abstract). A section is found by the words of its first
heading; one without a heading in that list is left out, never guessed.
"""

from __future__ import annotations

import re
from typing import BinaryIO, Iterable

from pypdf import PdfReader
from pypdf.errors import PyPdfError

_HEADING = re.compile(
    r"\\(?:section\*?(?:\[[^\]]*\])?|pdfbookmark\s*\[\d\])\s*"
    r"\{((?:[^{}]|\{[^{}]*\})*)\}"
)
_COMMENT = re.compile(r"(?<!\\)%.*")
_COMMAND = re.compile(r"\\[A-Za-z]+\*?")
_NUMBER = re.compile(r"^\d+(?:\.\d+)*\.?\s+")


def _plain(title: str) -> str:
    """The letters of a title: LaTeX and the PDF write the rest differently."""
    words = _COMMAND.sub("", _NUMBER.sub("", title.strip()))
    return "".join(letter for letter in words if letter.isalnum()).casefold()


def headings(pdf: BinaryIO) -> list[tuple[str, int]]:
    """The titles in the PDF's list of headings, with the page from 1."""
    try:
        reader = PdfReader(pdf)
        found = []
        waiting = list(reader.outline)
        while waiting:
            entry = waiting.pop(0)
            if isinstance(entry, list):
                waiting = entry + waiting
                continue
            page = reader.get_destination_page_number(entry)
            if page is not None and page >= 0:
                found.append((str(entry.title or ""), page + 1))
        return found
    except (PyPdfError, ValueError, KeyError, TypeError, RecursionError):
        return []


def places(pdf: BinaryIO, sections: Iterable[tuple[str, str]]) -> list[dict]:
    """``{"path", "page"}`` of each section, from its ``(path, text)``, by page."""
    left = [(_plain(title), page) for title, page in headings(pdf)]
    found = []
    for path, text in sections:
        match = _HEADING.search(_COMMENT.sub("", text))
        title = _plain(match[1]) if match else ""
        at = next((entry for entry in left if title and entry[0] == title), None)
        if at:
            left.remove(at)
            found.append({"path": path, "page": at[1]})
    return sorted(found, key=lambda place: place["page"])


__all__ = ["headings", "places"]

# EOF
