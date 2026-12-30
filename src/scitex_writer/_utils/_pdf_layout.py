#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_pdf_layout.py

"""Find layout faults a reader sees at once, in any finished PDF.

It reads the positions of letters and lines with pdfium, not the source, so it
works for LaTeX, browser and office output alike. Three faults are reported:

* ``lone-heading``      -- a heading is the last thing on a page
* ``nearly-empty-page`` -- a page holds only one or two left-over lines
* ``squeezed-column``   -- a narrow table column makes its rows long while a
  wider column beside it stays half empty

These are hints for a person who then looks at the page. No finding does not
mean that the page is well laid out. Scanned pages hold no letters and are
skipped. A bold sentence, a formula and a page that holds only a heading (a
divider) are taken as intended. Known false alarms: a short bold note without a
full stop is reported as ``lone-heading``, and a narrow column of long codes as
``squeezed-column``. On a page with two columns of running text each column is
looked at by itself; three columns are not.
"""

from __future__ import annotations

import ctypes
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import List, Optional, Tuple

from ._pdf_images import _PDFIUM_LOCK, _open_pdfium

LEFT_OVER_LINES = 2
"""A page with at most this many lines of its own is nearly empty."""

HEADING_SIZE = 1.08
"""A line this many times larger than the body text counts as a heading."""

SENTENCE_WORDS = 4
"""A line of this many words that ends with a full stop is a sentence."""

RELATIONS = "=≠≈≡≤≥∝∼"
"""A line with one of these signs is a formula, not a heading."""

SQUEEZED_LINES = 12
"""Columns with fewer wrapped lines are not worth a report."""

CELL_PADDING = 8.0
"""The most space, in pt, that a table cell leaves free beside its text."""

SQUEEZED_RATIO = 1.5
"""How much more text, in how much less width, makes a column squeezed."""

COLUMN_LINES = 10
"""Two columns of text are assumed only if this many lines share one gap."""

COLUMN_GAP = 8.0
"""The least width, in pt, of the gap between two columns."""

COLUMN_FILL = 0.8
"""Running text fills its column this far; the cells of a table do not."""

MARGIN_BAND = 0.12
"""Repeated lines in this part of the page height are headers and footers."""


@dataclass(frozen=True)
class LayoutFinding:
    """One fault: the page (from 1), its kind and a sentence for the author."""

    page: int
    kind: str
    message: str


@dataclass
class _Char:
    text: str
    left: float
    right: float
    low: float
    high: float
    size: float
    bold: bool

    @property
    def middle(self) -> float:
        return (self.low + self.high) / 2


@dataclass
class _Line:
    chars: List[_Char]

    @property
    def text(self) -> str:
        text = self.chars[0].text
        for before, char in zip(self.chars, self.chars[1:]):
            gap = char.left - before.right
            text += " " * (gap > 0.15 * (char.high - char.low)) + char.text
        return text

    @property
    def middle(self) -> float:
        return median(c.middle for c in self.chars)

    @property
    def low(self) -> float:
        return min(c.low for c in self.chars)

    @property
    def size(self) -> float:
        return median(c.size for c in self.chars)

    @property
    def bold(self) -> bool:
        return all(c.bold for c in self.chars)


@dataclass
class _Table:
    low: float
    high: float
    edges: List[float]


@dataclass
class _Page:
    height: float
    chars: List[_Char]
    lines: List[_Line]
    tables: List[_Table]
    drawn: List[Tuple[float, float, float, float]]  # left, low, right, high


def layout_findings(pdf_file) -> List[LayoutFinding]:
    """Return the layout faults of ``pdf_file``, in page order.

    Raises ``ValueError`` if the file cannot be read as a PDF.
    """
    pages = _read(Path(pdf_file))
    running = _running_lines(pages)
    for page in pages:
        page.lines = [x for x in page.lines if _running_key(page, x) not in running]
    sizes = [c.size for page in pages for x in page.lines for c in x.chars]
    body = median(sizes) if sizes else 0.0

    found = []
    for number, page in enumerate(pages, 1):
        last_page = number == len(pages)
        for message in (
            _nearly_empty(page, body, number == 1, last_page),
            None if last_page else _lone_heading(page, body),
        ):
            if message:
                found.append(LayoutFinding(number, *message))
        found += [LayoutFinding(number, *m) for m in _squeezed(page)]
    return found


def _nearly_empty(
    page: _Page, body: float, first: bool, last_page: bool
) -> Optional[Tuple[str, str]]:
    if first or page.drawn or not 0 < len(page.lines) <= LEFT_OVER_LINES:
        return None
    if not last_page and all(_looks_like_heading(x, body) for x in page.lines):
        return None  # a divider before the next part
    return (
        "nearly-empty-page",
        f"the page holds only: {_quote(' / '.join(x.text for x in page.lines))}",
    )


def _looks_like_heading(line: _Line, body: float) -> bool:
    return line.bold or line.size >= HEADING_SIZE * body


def _is_sentence_or_formula(text: str) -> bool:
    text = text.strip()
    if any(sign in text for sign in RELATIONS) or text.endswith("。"):
        return True
    return text.endswith(".") and len(text.split()) >= SENTENCE_WORDS


def _lone_heading(page: _Page, body: float) -> Optional[Tuple[str, str]]:
    if not page.lines:
        return None
    for lines in _columns(page):
        found = _heading_at_foot(page, lines, body)
        if found:
            return found
    return None


def _columns(page: _Page) -> List[List[_Line]]:
    """Return the lines of each of two text columns, or all lines as one."""
    gaps = []
    for line in page.lines:
        if any(t.low <= line.middle <= t.high for t in page.tables):
            continue
        for before, char in zip(line.chars, line.chars[1:]):
            if char.left - before.right >= COLUMN_GAP:
                gaps.append((before.right, char.left, line))
    best: List[Tuple[float, float, _Line]] = []
    for left, right, _ in gaps:
        middle = (left + right) / 2
        shared = [g for g in gaps if g[0] < middle < g[1]]
        best = max(best, shared, key=len)
    if len(best) < max(COLUMN_LINES, len(page.lines) / 2):
        return [page.lines]
    x = (max(g[0] for g in best) + min(g[1] for g in best)) / 2
    sides: List[List[_Line]] = [[], []]
    for line in page.lines:
        if any(c.left < x < c.right for c in line.chars) or not (
            any(line is g[2] for g in best)
            or line.chars[-1].right < x
            or line.chars[0].left > x
        ):
            sides[0].append(line)  # over the full width: it belongs to both
            sides[1].append(line)
            continue
        for side, chars in zip(
            sides,
            (
                [c for c in line.chars if c.right <= x],
                [c for c in line.chars if c.left >= x],
            ),
        ):
            if chars:
                side.append(_Line(chars))
    for left_side, side in ((True, sides[0]), (False, sides[1])):
        widths = [
            s.chars[-1].right - s.chars[0].left
            for s in side
            if (s.chars[-1].right <= x if left_side else s.chars[0].left >= x)
        ]
        if not widths or median(widths) < COLUMN_FILL * max(widths):
            return [page.lines]
    return sides


def _heading_at_foot(
    page: _Page, lines: List[_Line], body: float
) -> Optional[Tuple[str, str]]:
    *above, last = sorted(lines, key=lambda x: -x.middle)
    start, end = (
        min(x.chars[0].left for x in lines),
        max(x.chars[-1].right for x in lines),
    )

    if not _looks_like_heading(last, body) or _is_sentence_or_formula(last.text):
        return None
    if all(_looks_like_heading(x, body) for x in lines):
        return None  # a page of headings only is a title page
    if not last.bold and last.size < HEADING_SIZE * above[-1].size:
        return None  # the paragraph above goes on
    if any(t.low <= last.middle <= t.high for t in page.tables):
        return None
    if any(
        low < last.low and left < end and right > start
        for left, low, right, _ in page.drawn
    ):
        return None
    return "lone-heading", f"a heading is the last line: {_quote(last.text)}"


def _wrapped(lines: List[_Line], left: float, right: float) -> List[_Line]:
    """Return the lines of a cell column that were broken for lack of width.

    A line was broken if the first word of the next line had no room left in it.
    Short entries below each other, and numbers, are rows of their own.
    """
    if not lines:
        return []
    padding = min(CELL_PADDING, max(0.0, min(x.chars[0].left for x in lines) - left))
    room = right - left - 2 * padding
    broken = set()
    for n, (line, below) in enumerate(zip(lines, lines[1:])):
        if not all(any(c.text.isalpha() for c in x.chars) for x in (line, below)):
            continue
        word = [below.chars[0]]
        for char in below.chars[1:]:
            height = char.high - char.low
            if char.left - word[-1].right > 0.15 * height:
                break
            word.append(char)
        space = 0.25 * line.size
        needed = line.chars[-1].right - line.chars[0].left + space
        if needed + word[-1].right - word[0].left > room:
            broken |= {n, n + 1}
    return [lines[n] for n in sorted(broken)]


def _squeezed(page: _Page) -> List[Tuple[str, str]]:
    found = []
    for table in page.tables:
        columns, broken = [], []
        for left, right in zip(table.edges, table.edges[1:]):
            inside = [
                c
                for c in page.chars
                if left <= (c.left + c.right) / 2 < right
                and table.low <= c.middle <= table.high
            ]
            lines = _lines(inside)
            columns.append((right - left, lines))
            if len(_wrapped(lines, left, right)) >= SQUEEZED_LINES:
                broken.append(columns[-1])
        if not broken:
            continue
        width, lines = max(broken, key=lambda c: len(c[1]))
        roomy = [
            (w, x)
            for w, x in columns
            if w >= SQUEEZED_RATIO * width and len(lines) >= SQUEEZED_RATIO * len(x)
        ]
        if roomy:
            other, few = max(roomy, key=lambda c: c[0])
            found.append(
                (
                    "squeezed-column",
                    f"a column {width:.0f} pt wide holds {len(lines)} lines, one"
                    f" {other:.0f} pt wide only {len(few)}; the narrow one starts:"
                    f" {_quote(lines[0].text)}",
                )
            )
    return found


def _quote(text: str, limit: int = 60) -> str:
    text = text.strip()
    return f'"{text[:limit]}…"' if len(text) > limit else f'"{text}"'


def _running_key(page: _Page, line: _Line):
    """Name a header or footer line: its text without numbers, and its place."""
    place = line.middle / page.height
    if MARGIN_BAND < place < 1 - MARGIN_BAND:
        return None
    return re.sub(r"\d+", "#", re.sub(r"\s", "", line.text)), round(place, 2)


def _running_lines(pages: List[_Page]) -> set:
    counts = Counter(
        key for page in pages for key in {_running_key(page, x) for x in page.lines}
    )
    counts.pop(None, None)
    return {key for key, n in counts.items() if n >= 2 and n >= len(pages) / 2}


def _lines(chars: List[_Char]) -> List[_Line]:
    """Group letters whose middles lie on one height, from the top down."""
    lines: List[List[_Char]] = []
    for char in sorted(chars, key=lambda c: -c.middle):
        if lines:
            above = lines[-1]
            reach = max(char.high - char.low, above[0].high - above[0].low, 4.0) / 2
            if abs(above[0].middle - char.middle) < reach:
                above.append(char)
                continue
        lines.append([char])
    return [_Line(sorted(x, key=lambda c: c.left)) for x in lines]


def _tables(rules: List[Tuple[float, float, float]]) -> List[_Table]:
    """Join upright rules ``(x, low, high)`` that touch in height to tables."""
    groups: List[List[Tuple[float, float, float]]] = []
    low = 0.0
    for rule in sorted(rules, key=lambda r: -r[2]):
        if groups and rule[2] >= low - 2:
            groups[-1].append(rule)
            low = min(low, rule[1])
        else:
            groups.append([rule])
            low = rule[1]
    tables = []
    for group in groups:
        edges: List[float] = []
        for x in sorted(r[0] for r in group):
            if not edges or x - edges[-1] > 4:
                edges.append(x)
        if len(edges) >= 3:
            tables.append(
                _Table(min(r[1] for r in group), max(r[2] for r in group), edges)
            )
    return tables


def _read(path: Path) -> List[_Page]:
    import pypdfium2 as pdfium

    try:
        with _open_pdfium(path) as (document, page_count):
            return [_read_page(document, i) for i in range(page_count)]
    except (pdfium.PdfiumError, FileNotFoundError) as error:
        raise ValueError(f"cannot read {path} as a PDF: {error}") from error


def _read_page(document, number: int) -> _Page:
    """Read one page; the lock is free between pages, so rendering can go on."""
    with _PDFIUM_LOCK:
        page = document[number]
        try:
            height, rules, drawn, chars = _read_objects(page)
        finally:
            page.close()
    return _Page(height, chars, _lines(chars), _tables(rules), drawn)


def _read_objects(page):
    import pypdfium2.raw as raw

    height = page.get_height()
    rules, drawn = [], []
    kinds = (raw.FPDF_PAGEOBJ_PATH, raw.FPDF_PAGEOBJ_IMAGE, raw.FPDF_PAGEOBJ_SHADING)
    for item in page.get_objects(filter=kinds):
        left, low, right, high = item.get_bounds()
        if item.type == raw.FPDF_PAGEOBJ_PATH and right - left < 2 < high - low:
            rules.append(((left + right) / 2, low, high))
        elif min(right - left, high - low) >= 20:
            drawn.append((left, low, right, high))
    textpage = page.get_textpage()
    try:
        chars = _read_chars(textpage)
    finally:
        textpage.close()
    return height, rules, drawn, chars


def _read_chars(textpage) -> List[_Char]:
    import pypdfium2.raw as raw

    name = ctypes.create_string_buffer(256)
    flags = ctypes.c_int()
    chars = []
    for i in range(raw.FPDFText_CountChars(textpage)):
        text = chr(raw.FPDFText_GetUnicode(textpage, i))
        if not text.strip() or not text.isprintable():
            continue
        left, low, right, high = textpage.get_charbox(i, loose=True)
        length = raw.FPDFText_GetFontInfo(textpage, i, name, 256, flags)
        font = name.value.decode("utf-8", "replace").lower() if length else ""
        bold = (
            any(word in font for word in ("bold", "black", "heavy", "cmbx"))
            or raw.FPDFText_GetFontWeight(textpage, i) >= 600
        )
        size = raw.FPDFText_GetFontSize(textpage, i)
        chars.append(_Char(text, left, right, low, high, size, bold))
    return chars
