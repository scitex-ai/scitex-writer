"""What is new in a text since a version of it, and which step brought each word."""

from __future__ import annotations

import re
from dataclasses import dataclass
from itertools import groupby
from typing import Iterator, Optional

from .._together._merge import Compare

#: A word of letters and digits with the space behind it. Languages without
#: spaces between words are compared by letters.
_WORDS = re.compile(r"[A-Za-z0-9\u00c0-\u024f]+[ \t]*|.", re.DOTALL)
#: A word, its kind, and the step it comes from.
_Word = tuple[str, str, Optional[int]]


@dataclass(frozen=True)
class Piece:
    """``kind`` is ``same``, ``new`` or ``gone``; ``step`` counts from 1."""

    text: str
    kind: str
    step: Optional[int]


def trace(base: str, texts: list[str]) -> list[Piece]:
    """The last of ``texts`` with what is new since ``base``, and what is gone.

    A word that came and went meanwhile is not told: the reader never saw it.
    """
    lines = [[(word, "same", None) for word in _words(line)] for line in _lines(base)]
    for number, text in enumerate(texts, 1):
        lines = _next(lines, text, number)
    words = [word for line in lines for word in line]
    return [
        Piece("".join(word for word, *_ in run), *key)
        for key, run in groupby(words, key=lambda word: word[1:])
    ]


def _next(lines: list[list[_Word]], text: str, number: int) -> list[list[_Word]]:
    """``lines`` after one step more. A line may hold words that are gone."""
    compare, new, result, done = Compare(), _lines(text), [], 0
    for i, j, k, m in compare([_now(line) for line in lines], new, 1):
        result += lines[done:i]
        old = [word for line in lines[i:j] for word in line]
        result.append(list(_mixed(old, _words("".join(new[k:m])), number, compare)))
        done = j
    return result + lines[done:]


def _mixed(old: list[_Word], new: list[str], number: int, compare) -> Iterator[_Word]:
    living = [n for n, word in enumerate(old) if word[1] != "gone"]
    done = 0
    for i, j, k, m in compare([old[n][0] for n in living], new, 4):
        start = living[i] if i < len(living) else len(old)
        end = living[j - 1] + 1 if j > i else start
        yield from old[done:start]
        for text, kind, step in old[start:end]:
            if kind != "new":
                yield text, "gone", number if kind == "same" else step
        yield from ((text, "new", number) for text in new[k:m])
        done = end
    yield from old[done:]


def _now(line: list[_Word]) -> str:
    return "".join(text for text, kind, _step in line if kind != "gone")


def _lines(text: str) -> list[str]:
    return text.splitlines(True)


def _words(text: str) -> list[str]:
    return _WORDS.findall(text)


# EOF
