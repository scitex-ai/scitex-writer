#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_utils/_pdf_layout.py

"""Find layout faults a reader sees at once, in any finished PDF.

It reads the positions of letters and lines with pdfium, not the source, so it
works for LaTeX, browser and office output alike. A finding has a level.

``error``: the positions prove it.

* ``text-cut-off``      -- a line runs off the page
* ``text-overlap``      -- letters are printed on top of other letters
* ``squeezed-column``   -- a narrow table column wraps its text into long rows
  while a wider column beside it stays half empty

``look``: possible, and only a person who looks at the page can tell.

* ``lone-heading``      -- a heading, or another bold or larger line, is the
  last thing on a page
* ``left-over-lines``   -- the last page holds only one or two lines; a colophon
  or an attribution may be short on purpose
* ``nearly-empty-page`` -- a page holds only one or two lines; a divider does too
* ``squeezed-column``   -- as above, but without rules between the rows its lines
  may be rows of their own

This list is wide on purpose: a needless look costs seconds, a missed heading
goes out. No finding does not mean that the page is well laid out. Scanned pages
hold no letters and are skipped; text cut off inside a page, by a figure or a
cell, is not seen. On a page with two columns of running text each column is
looked at by itself; three columns are not.
"""

from __future__ import annotations

import ctypes
import os
import re
import stat
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from statistics import median
from typing import List, Optional, Tuple

from ._pdf_images import _PDFIUM_LOCK, _open_pdfium

ERROR = "error"
"""The positions on the page prove the fault."""

LOOK = "look"
"""A person has to look: it is a fault on one page and intended on another."""

LEFT_OVER_LINES = 2
"""A page with at most this many lines of its own is nearly empty."""

HEADING_SIZE = 1.08
"""A line this many times larger than the body text counts as a heading."""

SQUEEZED_LINES = 12
"""Shorter columns are not worth a report."""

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

CUT = 1.0
"""A letter this far, in pt, outside the page is cut off."""

OVERLAP = 0.3
"""This part of the smaller letter must be covered by the other one."""

OVERLAP_LETTERS = 3
"""So many letters on one line must overlap; one or two may be a formula."""

MARGIN_BAND = 0.12
"""Repeated lines in this part of the page height are headers and footers."""


@dataclass(frozen=True)
class LayoutFinding:
    """One fault: page (from 1), level, kind and a sentence that quotes the line."""

    page: int
    level: str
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
    index: int
    ink: Tuple[float, float, float, float]  # left, low, right, high
    seen: bool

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
    box: Tuple[float, float, float, float]  # left, low, right, high
    chars: List[_Char]
    lines: List[_Line]
    tables: List[_Table]
    drawn: List[Tuple[float, float, float, float]]  # left, low, right, high
    level_rules: List[Tuple[float, float, float]]  # left, right, height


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
        faults = _cut_off(page) + _overlapping(page) + _squeezed(page)
        faults.append(_short_page(page, body, number == 1, last_page))
        if not last_page:
            faults.append(_lone_heading(page, body))
        found += [LayoutFinding(number, *fault) for fault in faults if fault]
    return found


def _short_page(
    page: _Page, body: float, first: bool, last_page: bool
) -> Optional[Tuple[str, str, str]]:
    if first or page.drawn or not 0 < len(page.lines) <= LEFT_OVER_LINES:
        return None
    message = f"the page holds only: {_quote(' / '.join(x.text for x in page.lines))}"
    if last_page and not all(_is_heading(x, body) for x in page.lines):
        return LOOK, "left-over-lines", message
    return LOOK, "nearly-empty-page", message


def _is_heading(line: _Line, body: float) -> bool:
    return line.bold or line.size >= HEADING_SIZE * body


def _lone_heading(page: _Page, body: float) -> Optional[Tuple[str, str, str]]:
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
) -> Optional[Tuple[str, str, str]]:
    *above, last = sorted(lines, key=lambda x: -x.middle)
    start, end = (
        min(x.chars[0].left for x in lines),
        max(x.chars[-1].right for x in lines),
    )

    if not _is_heading(last, body) or all(_is_heading(x, body) for x in lines):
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
    return LOOK, "lone-heading", f"a heading is the last line: {_quote(last.text)}"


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


def _squeezed(page: _Page) -> List[Tuple[str, str, str]]:
    """Report a narrow column that is long beside a wide one that is not.

    Only rules above and below a cell prove that its lines are one wrapped text.
    Otherwise they may be rows of their own, such as a column of numbers.
    """
    found = []
    for table in page.tables:
        columns = []
        for left, right in zip(table.edges, table.edges[1:]):
            inside = [
                c
                for c in page.chars
                if left <= (c.left + c.right) / 2 < right
                and table.low <= c.middle <= table.high
            ]
            columns.append((left, right, _lines(inside)))
        if not columns:
            continue
        left, right, lines = max(columns, key=lambda c: len(c[2]))
        width = right - left
        roomy = [
            (b - a, x)
            for a, b, x in columns
            if b - a >= SQUEEZED_RATIO * width and len(lines) >= SQUEEZED_RATIO * len(x)
        ]
        if len(lines) < SQUEEZED_LINES or not roomy:
            continue
        wrapped = sum(
            len(_wrapped(cell, left, right))
            for cell in _cells(page, table, lines, (left + right) / 2)
        )
        other, few = max(roomy, key=lambda c: c[0])
        found.append(
            (
                ERROR if wrapped >= SQUEEZED_LINES else LOOK,
                "squeezed-column",
                f"a column {width:.0f} pt wide holds {len(lines)} lines, one"
                f" {other:.0f} pt wide only {len(few)}; the narrow one starts:"
                f" {_quote(lines[0].text)}",
            )
        )
    return found


def _cells(
    page: _Page, table: _Table, lines: List[_Line], x: float
) -> List[List[_Line]]:
    """Return the lines of each cell of a column that has a rule on both sides."""
    rules = sorted(
        (
            y
            for left, right, y in page.level_rules
            if left <= x <= right and table.low - 2 <= y <= table.high + 2
        ),
        reverse=True,
    )
    return [
        [line for line in lines if low < line.middle < high]
        for high, low in zip(rules, rules[1:])
    ]


def _cut_off(page: _Page) -> List[Tuple[str, str, str]]:
    """Report lines of which a part lies outside the page."""
    left, low, right, high = page.box

    def beyond(ink):
        return (
            ink[0] < left - CUT
            or ink[1] < low - CUT
            or ink[2] > right + CUT
            or ink[3] > high + CUT
        )

    def visible(ink):
        return ink[0] < right and ink[2] > left and ink[1] < high and ink[3] > low

    found = []
    for line in _lines(page.chars):
        inks = [c.ink for c in line.chars if c.seen]
        if any(map(beyond, inks)) and any(map(visible, inks)):
            message = f"a line runs off the page: {_quote(line.text)}"
            found.append((ERROR, "text-cut-off", message))
    return found


def _overlapping(page: _Page) -> List[Tuple[str, str, str]]:
    """Report letters printed on top of other letters, once a page.

    Letters that follow each other may touch (kerning, slanted type), a letter
    printed twice is a way to make it bold, and a much larger one a watermark.
    """
    chars = [c for c in page.chars if c.seen and c.text.isalnum()]
    chars.sort(key=lambda c: c.ink[0])
    hits: Counter = Counter()
    first = {}
    for n, a in enumerate(chars):
        for b in chars[n + 1 :]:
            if b.ink[0] >= a.ink[2]:
                break
            if a.text == b.text or abs(a.index - b.index) <= 2:
                continue
            if max(a.size, b.size) > 1.5 * min(a.size, b.size):
                continue
            wide = min(a.ink[2], b.ink[2]) - b.ink[0]
            tall = min(a.ink[3], b.ink[3]) - max(a.ink[1], b.ink[1])
            if tall <= 0 or wide * tall < OVERLAP * min(_area(a), _area(b)):
                continue
            place = round(a.middle / max(a.size, 1.0))
            hits[place] += 1
            first.setdefault(place, a)
    if not hits or max(hits.values()) < OVERLAP_LETTERS:
        return []
    start = first[max(hits, key=lambda p: hits[p])]
    near = [
        c
        for c in sorted(page.chars, key=lambda c: c.index)
        if abs(c.middle - start.middle) < start.size / 4
    ]
    text = _quote(_Line(near).text)
    return [(ERROR, "text-overlap", f"letters lie on top of each other near: {text}")]


def _area(char: _Char) -> float:
    left, low, right, high = char.ink
    return (right - left) * (high - low)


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
        if not stat.S_ISREG(os.stat(path).st_mode):
            raise OSError("not a regular file")  # opening a pipe would wait
        with open(path, "rb"):
            pass  # the system says best why a file is out of reach
        with _open_pdfium(path) as (document, page_count):
            return [_read_page(document, i) for i in range(page_count)]
    except (pdfium.PdfiumError, OSError) as error:
        raise ValueError(f"cannot read {path} as a PDF: {error}") from error


def _read_page(document, number: int) -> _Page:
    """Read one page; the lock is free between pages, so rendering can go on."""
    with _PDFIUM_LOCK:
        page = document[number]
        try:
            read = _read_objects(page)
        finally:
            page.close()
    height, box, rules, level_rules, drawn, chars = read
    return _Page(height, box, chars, _lines(chars), _tables(rules), drawn, level_rules)


def _read_objects(page):
    import pypdfium2.raw as raw

    height, box = page.get_height(), page.get_cropbox()
    rules, level_rules, drawn = [], [], []
    kinds = (raw.FPDF_PAGEOBJ_PATH, raw.FPDF_PAGEOBJ_IMAGE, raw.FPDF_PAGEOBJ_SHADING)
    for item in page.get_objects(filter=kinds):
        left, low, right, high = item.get_bounds()
        if item.type == raw.FPDF_PAGEOBJ_PATH and right - left < 2 < high - low:
            rules.append(((left + right) / 2, low, high))
        elif item.type == raw.FPDF_PAGEOBJ_PATH and high - low < 2 < right - left:
            level_rules.append((left, right, (low + high) / 2))
        elif min(right - left, high - low) >= 20:
            drawn.append((left, low, right, high))
    textpage = page.get_textpage()
    try:
        chars = _read_chars(textpage)
    finally:
        textpage.close()
    return height, box, rules, level_rules, drawn, chars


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
        ink = textpage.get_charbox(i)
        mode = raw.FPDFTextObj_GetTextRenderMode(
            raw.FPDFText_GetTextObject(textpage, i)
        )
        seen = mode != raw.FPDF_TEXTRENDERMODE_INVISIBLE
        chars.append(_Char(text, left, right, low, high, size, bold, i, ink, seen))
    return chars
