#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_word_references.py

r"""The reference list of a Word paper, and the numbers in the text.

Every reference becomes a BibTeX entry that prints the text as it was typed.
"[1, 3-5]" in the text becomes ``\citep{...}`` when all these numbers are in
the list. A number means the reference with that number in the list, also when
one was deleted from it. Raised numbers are citations only in a paper without
bracketed ones: "cm²", "10⁵" and "χ²" stay as they are, and so do two numbers
that are a result: "IQR [2, 5]". :attr:`References.places` holds every number
that became a citation, for the author to check.
"""

from __future__ import annotations

import re
from typing import Optional

from ._tex_scan import plain

__all__ = ["References", "read_entries"]

_LIST = r"\d{1,3}(?:\s*[,，、\-–‐−〜~]\s*\d{1,3})*"
_BRACKETS = re.compile(rf"[\[［]({_LIST})[\]］]")
_RAISED = re.compile(
    rf"(?P<word>\\text(?:it|bf)\{{[^{{}}]*\}}|[A-Za-zµμ]*|\S)"
    rf"\\textsuperscript\{{[\[(]?(?P<numbers>{_LIST})[\])]?\}}"
)
#: Behind these, a raised 2 or 3 is a power or a charge.
_POWERS = frozenset(
    "chi eta omega epsilon phi rho tau sigma "
    "Al Ba Ca Cd Co Cr Cu Fe Hg K La Li Mg Mn Na Ni Pb Sn Sr Ti Zn".split()
)
_GREEK = re.compile(r"[\u0370-\u03ff\u1f00-\u1fff]\Z")
#: Behind these, or behind a number, "[2, 5]" is a result.
_RESULT = re.compile(
    r"(?:\b(?:IQR|CI|CrI|HDI|PI|(?i:intervals?|rang(?:e|es|ed|ing)|quartiles?"
    r"|percentiles?|quantiles?|limits|bounds|min(?:imum)?\W+max(?:imum)?))\b"
    r"|範囲|区間|分位)[\s:=,(（：は]*\Z|\d(?:\\?%)?\s*\Z"
)
_UNITS = frozenset("m cm mm km µm μm nm s ms h kg g mol l dm in ft R r n x y".split())
_NUMBER = re.compile(r"^\s*(?:[\[［(（](\d+)[\]］)）]|(\d+)[.．)）、])[\s　]*")


def _key(number: int) -> str:
    """The number first: natbib prints a stray "." in front of entries whose
    keys begin with the same three letters."""
    return f"{number:03d}-ref"


def read_entries(texts: list) -> list:
    """``(number, text)`` of the references, by the number typed in front.

    A line without a number continues the one before it. In a list without
    numbers, and for a number typed twice, the place in the list counts.
    """
    numbered = sum(bool(_NUMBER.match(text)) for text in texts) * 2 > len(texts)
    found: list = []
    for text in texts:
        cleaned = _NUMBER.sub("", text).replace(r"\\", " ").strip()
        if numbered and found and not _NUMBER.match(text):
            found[-1][1] += " " + cleaned
        elif cleaned:
            typed = _NUMBER.match(text) if numbered else None
            found.append([int(typed[1] or typed[2]) if typed else 0, cleaned])
    taken = {number for number, _ in found}
    entries: dict = {}
    for place, (number, cleaned) in enumerate(found, 1):
        if not number or number in entries:
            number = max(taken) + 1 if numbered else place
            taken.add(number)
        entries[number] = cleaned
    return list(entries.items())


def _numbers(written: str) -> list:
    """``"1, 3-5"`` -> ``[1, 3, 4, 5]``."""
    found: list = []
    for part in re.split(r"[,，、]", written):
        ends = [int(number) for number in re.findall(r"\d+", part)]
        found += range(ends[0], ends[-1] + 1)
    return found


class References:
    """The entries of the list, ``(number, text)``."""

    def __init__(self, entries: list):
        self.entries = dict(entries)
        self.cited: set = set()
        #: The words in front of each number that became a citation, and it.
        self.places: list = []
        #: The same for numbers in brackets that stay as they were typed.
        self.kept: list = []

    def bib(self) -> str:
        return "".join(
            f"@misc{{{_key(number)},\n  note = {{{text}}}\n}}\n"
            for number, text in self.entries.items()
        )

    def not_cited(self) -> dict:
        """Number -> key of the references no number in the text points to."""
        return {n: _key(n) for n in self.entries if n not in self.cited}

    def linked(self, texts: list) -> list:
        """``texts`` with the numbers that point to the list as citations."""
        found = [_BRACKETS.sub(self._bracketed, t) for t in texts]
        return found if self.cited else [_RAISED.sub(self._raised, t) for t in texts]

    def _bracketed(self, match: re.Match) -> str:
        pair = len(re.findall(r"\d+", match[1])) == 2
        result = pair and _RESULT.search(match.string[: match.start()])
        cited = None if result else self._cite(match[1], match)
        if cited is None:
            self.kept.append(self._place(match, match[1]))
        return cited or match[0]

    @staticmethod
    def _place(match: re.Match, written: str) -> str:
        """The words in front of a number, and the number."""
        before = plain(match.string[: match.start()][-60:]).split()[-3:]
        word = plain(match.groupdict().get("word") or "")
        return f"{' '.join(before)} {word}[{written}]".strip()

    def _cite(self, written: str, match: re.Match) -> Optional[str]:
        numbers = _numbers(written)
        if not numbers or not all(n in self.entries for n in numbers):
            return None
        self.cited.update(numbers)
        self.places.append(self._place(match, written))
        return r"\citep{" + ",".join(map(_key, numbers)) + "}"

    def _raised(self, match: re.Match) -> str:
        word = match["word"]
        bare = re.sub(r"\\text(?:it|bf)\{([^{}]*)\}", r"\1", word).strip()
        if not bare or bare in _UNITS or bare.isdigit():
            return match[0]
        power = bare in _POWERS or _GREEK.search(bare)
        if power and match["numbers"] in ("2", "3"):
            return match[0]
        cited = self._cite(match["numbers"], match)
        return f"{word}{cited}" if cited else match[0]


# EOF
