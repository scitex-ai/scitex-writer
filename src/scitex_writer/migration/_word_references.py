#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_word_references.py

r"""The reference list of a Word paper, and the numbers in the text.

Every reference becomes a BibTeX entry that prints the text as it was typed.
"[1, 3-5]" in the text becomes ``\citep{...}`` when all these numbers are in
the list. Raised numbers are citations only in a paper without bracketed ones:
"cm²" and "10⁵" stay as they are.
"""

from __future__ import annotations

import re
from typing import Optional

__all__ = ["References", "read_entries"]

_LIST = r"\d{1,3}(?:\s*[,，、\-–‐−〜~]\s*\d{1,3})*"
_BRACKETS = re.compile(rf"[\[［]({_LIST})[\]］]")
_RAISED = re.compile(
    rf"(?P<word>[A-Za-zµμ]*|\S)\\textsuperscript\{{[\[(]?(?P<numbers>{_LIST})[\])]?\}}"
)
_UNITS = frozenset("m cm mm km µm μm nm s ms h kg g mol l dm in ft R r n x y".split())
_NUMBER = re.compile(r"^\s*(?:[\[［(（]\d+[\]］)）]|\d+[.．)）、])[\s　]*")


def _key(number: int) -> str:
    """The number first: natbib prints a stray "." in front of entries whose
    keys begin with the same three letters."""
    return f"{number:03d}-ref"


def read_entries(texts: list) -> list:
    """The references; a line without a number continues the one before it."""
    numbered = sum(bool(_NUMBER.match(text)) for text in texts) * 2 > len(texts)
    found: list = []
    for text in texts:
        cleaned = _NUMBER.sub("", text).replace(r"\\", " ").strip()
        if numbered and found and not _NUMBER.match(text):
            found[-1] += " " + cleaned
        elif cleaned:
            found.append(cleaned)
    return found


def _numbers(written: str) -> list:
    """``"1, 3-5"`` -> ``[1, 3, 4, 5]``."""
    found: list = []
    for part in re.split(r"[,，、]", written):
        ends = [int(number) for number in re.findall(r"\d+", part)]
        found += range(ends[0], ends[-1] + 1)
    return found


class References:
    """The entries of the list, numbered from 1 as they stand there."""

    def __init__(self, entries: list):
        self.entries = entries
        self.cited: set = set()

    def bib(self) -> str:
        return "".join(
            f"@misc{{{_key(number)},\n  note = {{{text}}}\n}}\n"
            for number, text in enumerate(self.entries, 1)
        )

    def not_cited(self) -> dict:
        """Number -> key of the references no number in the text points to."""
        numbers = range(1, len(self.entries) + 1)
        return {n: _key(n) for n in numbers if n not in self.cited}

    def linked(self, texts: list) -> list:
        """``texts`` with the numbers that point to the list as citations."""
        found = [_BRACKETS.sub(lambda m: self._cite(m[1]) or m[0], t) for t in texts]
        return found if self.cited else [_RAISED.sub(self._raised, t) for t in texts]

    def _cite(self, written: str) -> Optional[str]:
        numbers = _numbers(written)
        if not numbers or not all(1 <= n <= len(self.entries) for n in numbers):
            return None
        self.cited.update(numbers)
        return r"\citep{" + ",".join(map(_key, numbers)) + "}"

    def _raised(self, match: re.Match) -> str:
        word = match["word"]
        if not word or word in _UNITS or word.isdigit():
            return match[0]
        cited = self._cite(match["numbers"])
        return f"{word}{cited}" if cited else match[0]


# EOF
