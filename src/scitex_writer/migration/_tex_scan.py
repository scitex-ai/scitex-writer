#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_tex_scan.py

r"""Find commands and their arguments in a LaTeX text, without running it.

All functions work on the *masked* text: comments and verbatim blocks blanked,
every offset unchanged. So a ``\section`` behind a ``%`` is not found, and a
span found in the masked text is the same span in the text itself.
"""

from __future__ import annotations

import re
from typing import Iterable, Iterator, NamedTuple, Optional

__all__ = [
    "Command",
    "commands",
    "cut",
    "environments",
    "group_end",
    "mask",
    "option_end",
    "plain",
    "with_argument",
]

_COMMENT = re.compile(r"(?<!\\)((?:\\\\)*)(%[^\n]*)")
_VERBATIM = ("verbatim", "verbatim*", "lstlisting", "minted", "Verbatim", "comment")
_LONGEST_OPTION = 5000
_ESCAPED_OR_BRACE = re.compile(r"\\.|[{}]", re.DOTALL)
_GAP = re.compile(r"[ \t]*\n?[ \t]*")


def _blank(text: str) -> str:
    return re.sub(r"[^\n]", " ", text)


def mask(text: str) -> str:
    """``text`` with comments and verbatim blocks blanked, offsets the same."""
    kept, at = [], 0
    for block in environments(text, _VERBATIM):
        kept += [text[at : block.start], _blank(text[block.start : block.end])]
        at = block.end
    text = "".join(kept) + text[at:]
    return _COMMENT.sub(lambda m: m[1] + " " * len(m[2]), text)


def group_end(masked: str, opening: int) -> int:
    """Index after the ``}`` that closes the ``{`` at ``opening``; -1: none."""
    depth = 0
    for match in _ESCAPED_OR_BRACE.finditer(masked, opening):
        if match[0] == "{":
            depth += 1
        elif match[0] == "}":
            depth -= 1
            if depth == 0:
                return match.end()
    return -1


def option_end(masked: str, opening: int) -> int:
    """Index after the ``]`` that closes the ``[`` at ``opening``; -1: none."""
    at = opening + 1
    last = min(len(masked), opening + _LONGEST_OPTION)
    while at < last:
        if masked[at] == "\\":
            at += 2
        elif masked[at] == "{":
            at = group_end(masked, at)
            if at < 0:
                return -1
        elif masked[at] == "]":
            return at + 1
        else:
            at += 1
    return -1


class Command(NamedTuple):
    r"""``\name*[option]{argument}`` and where it stands.

    ``option`` and ``argument`` are ``(start, end)`` of what is inside.
    """

    name: str
    start: int
    end: int
    option: Optional[tuple]
    argument: tuple


def with_argument(masked: str, name: str, start: int, at: int) -> Optional[Command]:
    r"""The command ``name`` whose name ends at ``at``; None without a ``{...}``."""
    if masked[at : at + 1] == "*":
        at += 1
    option = None
    while True:
        behind = _GAP.match(masked, at).end()
        if masked[behind : behind + 1] != "[":
            break
        end = option_end(masked, behind)
        if end < 0:
            return None
        option = option or (behind + 1, end - 1)
        at = end
    if masked[behind : behind + 1] != "{":
        return None
    end = group_end(masked, behind)
    if end < 0:
        return None
    return Command(name, start, end, option, (behind + 1, end - 1))


def commands(masked: str, names: Iterable[str]) -> Iterator[Command]:
    r"""Every ``\name[option]{argument}`` of ``names``, in order."""
    choice = "|".join(map(re.escape, names))
    pattern = re.compile(rf"(?<!\\)(?:\\\\)*(\\({choice})(?![A-Za-z@]))")
    for match in pattern.finditer(masked):
        found = with_argument(masked, match[2], match.start(1), match.end(1))
        if found:
            yield found


def environments(masked: str, names: Iterable[str]) -> Iterator[Command]:
    r"""Every ``\begin{name}...\end{name}``; ``argument`` is what is between."""
    choice = "|".join(map(re.escape, names))
    opening = re.compile(rf"\\begin\s*\{{({choice})\}}(?:[ \t]*\[[^\]]*\])?")
    unclosed, at = set(), 0
    while match := opening.search(masked, at):
        name, at = match[1], match.end()
        if name in unclosed:
            continue
        closing = re.compile(rf"\\end\s*\{{{re.escape(name)}\}}").search(masked, at)
        if closing is None:
            unclosed.add(name)
            continue
        body = (match.end(), closing.start())
        at = closing.end()
        yield Command(name, match.start(), at, None, body)


def cut(text: str, spans: Iterable[tuple]) -> str:
    """``text`` without ``spans`` (``(start, end)``; they may overlap)."""
    kept, at = [], 0
    for start, end in sorted(spans):
        if start > at:
            kept.append(text[at:start])
        at = max(at, end)
    kept.append(text[at:])
    return "".join(kept)


def plain(tex: str) -> str:
    """A heading as a person reads it, for messages and for comparing."""
    text = re.sub(r"\\label\s*\{[^{}]*\}", " ", mask(tex))
    text = re.sub(r"\\\\|~", " ", text)
    text = re.sub(r"\\([&%#_$])", r"\1", text)
    text = re.sub(r"\\[A-Za-z@]+\*?", " ", text)
    return " ".join(re.sub(r"[{}]", "", text).split())


# EOF
