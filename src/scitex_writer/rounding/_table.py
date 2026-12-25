#!/usr/bin/env python3
# File: src/scitex_writer/rounding/_table.py

"""How the writers 2.0.0 to 2.63.0 printed the numbers of a table from a CSV.

They cut a decimal number to three places, wrote one below 0.01 with three
figures, and since 2.23.1 filled a column with zeros up to its longest number:
0.04996 became 0.05. A table prints its CSV as it is written now; this keeps
the old rule, to name the cells it changed.
"""

import csv
import re
from decimal import Decimal
from io import StringIO
from typing import Iterator, Optional

_NUMBER = re.compile(r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d{1,3})?")
_WHOLE = re.compile(r"[+-]?\d+")
#: Rows a table shows; of a longer one the first 28 and the last 2.
_MOST_ROWS = 30


def _alone(text: str) -> Optional[str]:
    """The number as it was printed without its column; None for other text."""
    if not _NUMBER.fullmatch(text):
        return None
    if _WHOLE.fullmatch(text):
        return text
    number = float(text)
    if number in (float("inf"), float("-inf")):
        return None
    if number.is_integer():
        return str(int(number))
    if abs(number) < 0.01:
        return f"{number:.2e}"
    return f"{number:.3f}".rstrip("0").rstrip(".")


def printed_before(column: list[str]) -> list[Optional[str]]:
    """What an older writer printed for each cell of one column.

    >>> printed_before(["0.04996", "0.5", "3", "a"])
    ['0.05', '0.50', '3.00', None]
    """
    shown = [_alone(cell) for cell in column]
    places = [len(s.partition(".")[2]) for s in shown if s and "e" not in s]
    longest = max(places, default=0)
    if not longest:
        return shown
    return [
        f"{float(cell):.{longest}f}" if s and "e" not in s else s
        for cell, s in zip(column, shown)
    ]


def _rows(text: str) -> list[tuple[int, list[str]]]:
    """The rows below the header, each with its line in the file."""
    reader, found, line = csv.reader(StringIO(text, newline="")), [], 1
    try:
        for row in reader:
            if row:
                found.append((line, [cell.strip() for cell in row]))
            line = reader.line_num + 1
    except csv.Error:
        pass
    return found[1:]


def cells(text: str) -> Iterator[dict]:
    """The cells of a CSV that an older writer printed in another form.

    Each has ``line``, ``written``, ``printed`` and ``changed`` (another value,
    not only other zeros). Rows that a long table left out are not looked at.
    """
    rows = _rows(text)
    if len(rows) > _MOST_ROWS:
        rows = rows[: _MOST_ROWS - 2] + rows[-2:]
    width = max((len(row) for _, row in rows), default=0)
    columns = [
        printed_before([row[at] if at < len(row) else "" for _, row in rows])
        for at in range(width)
    ]
    for number, (line, row) in enumerate(rows):
        for at, written in enumerate(row):
            printed = columns[at][number]
            if printed is None or printed == written:
                continue
            changed = Decimal(printed) != Decimal(written)
            yield {
                "line": line, "written": written, "printed": printed,
                "changed": changed,
            }  # fmt: skip


def rounded_in(text: str, table: str) -> list[dict]:
    """The rounded cells of a CSV that stand rounded in this compiled table."""
    there = {cell.strip() for cell in re.split(r"(?<!\\)&|\\\\|\n", table)}
    return [
        cell
        for cell in cells(text)
        if cell["changed"] and cell["printed"] in there and cell["written"] not in there
    ]


__all__ = ["cells", "printed_before", "rounded_in"]

# EOF
