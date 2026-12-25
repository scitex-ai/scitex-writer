#!/usr/bin/env python3
# File: src/scitex_writer/rounding/_number.py

r"""What siunitx prints for one number under its settings for rounding.

Follows siunitx 3 with ``round-mode=figures`` and ``round-mode=places``, as
seen in its PDF output: a half is rounded up, zeros are added up to the
precision, zero itself and a number with an uncertainty stay as they are.
"""

import re
from dataclasses import dataclass
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal
from typing import Optional

_NUMBER = re.compile(
    r"(?P<before>(?:<|>|=|\\(?:pm|mp|le|leq|ge|geq|ll|gg|sim|approx)(?![a-zA-Z]))?)"
    r"(?P<sign>[+-]?)"
    r"(?=[.,]?\d)(?P<whole>\d*)(?:[.,](?P<part>\d*))?"
    r"(?P<uncertain>(?:\(\d[\d.,]*\)|(?:\+-|\\pm(?![a-zA-Z])|±)[\d.,]+)*)"
    r"(?:[eEdD](?P<power>[+-]?\d+))?"
)


@dataclass(frozen=True)
class Rounding:
    """The settings that decide how a number is printed."""

    mode: str = "none"
    precision: int = 2
    pad: bool = True
    even: bool = False
    parse: bool = True


def _in_groups(digits: str, from_the_left: bool) -> str:
    """Digits in groups of three when there are five or more, as siunitx does."""
    if len(digits) < 5:
        return digits
    first = 0 if from_the_left else len(digits) % 3
    groups = [digits[:first]] if first else []
    groups += [digits[i : i + 3] for i in range(first, len(digits), 3)]
    return " ".join(groups)


def _rounded(value: Decimal, rule: Rounding) -> Decimal:
    """``value`` (positive) after the rounding; its exponent says the zeros."""
    how = ROUND_HALF_EVEN if rule.even else ROUND_HALF_UP
    if rule.mode == "places":
        last = -rule.precision
    else:
        last = value.adjusted() - rule.precision + 1
        # 9.995 becomes 10.0, not 10.00.
        if value.quantize(Decimal(1).scaleb(last), how).adjusted() > value.adjusted():
            last += 1
    if value.as_tuple().exponent >= last and not rule.pad:
        return value
    return value.quantize(Decimal(1).scaleb(last), how)


def printed(written: str, rule: Rounding) -> Optional[tuple[str, bool]]:
    r"""What the PDF shows for ``written``, and whether that is another value.

    None when siunitx has no such number (``\num{1/3}`` stops the compile).

    >>> printed("12345", Rounding("figures", 3))
    ('12 300', True)
    >>> printed("5", Rounding("figures", 3))
    ('5.00', False)
    """
    if not rule.parse:
        return written, False
    found = _NUMBER.fullmatch(re.sub(r"\s", "", written))
    if not found:
        return None
    whole, part = found["whole"].lstrip("0") or "0", found["part"] or ""
    if len(whole) + len(part) > 200:
        return None
    value = Decimal(f"{whole}.{part}" if part else whole)
    shown = value
    if rule.mode in ("figures", "places") and value and not found["uncertain"]:
        shown = _rounded(value, rule)
    left, _, right = f"{shown:f}".partition(".")
    text = _in_groups(left, False)
    if right:
        text += "." + _in_groups(right, True)
    sign = "-" if found["sign"] == "-" else ""
    power = f"e{found['power']}" if found["power"] else ""
    text = f"{found['before']}{sign}{text}{found['uncertain']}{power}"
    return text, shown != value


def plain(written: str) -> str:
    """``written`` without what siunitx leaves out whatever the rounding."""
    result = printed(written, Rounding())
    return result[0] if result else written


#: The first number of a table cell; a text around it is printed as it is.
_IN_CELL = re.compile(
    r"(?:<|>|=)?\s*[+-]?\s*(?:\d[\d ]*(?:[.,]\d*)*|[.,]\d+)"
    r"(?:\s*\(\d[\d.,]*\)|\s*(?:\+-|\\pm(?![a-zA-Z])|±)\s*[\d.,]+)?"
    r"(?:\s*[eEdD][+-]?\d+)?"
)


def in_cell(cell: str) -> Optional[str]:
    """The number of a cell of an ``S`` column; None for text or ``{...}``."""
    found = _IN_CELL.search(cell)
    return found[0].strip() if found else None


_THOUSANDS = re.compile(r"[<>=+-]*[1-9]\d{0,2}(?:,\d{3})+(?:\.\d*)?")


def comma(written: str) -> str:
    """How a comma in a number is meant: thousands, decimal, or none.

    ``1,234`` and ``12,345,678`` look like thousands. ``0,123`` and ``1,23``
    can only be decimal numbers: groups of thousands have three digits and do
    not start with 0.
    """
    number = re.sub(r"\s", "", written)
    if "," not in number:
        return ""
    return "thousands" if _THOUSANDS.fullmatch(number) else "decimal"


__all__ = ["Rounding", "comma", "in_cell", "plain", "printed"]

# EOF
