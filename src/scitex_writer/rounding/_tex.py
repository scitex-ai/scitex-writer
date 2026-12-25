#!/usr/bin/env python3
# File: src/scitex_writer/rounding/_tex.py

"""Small pieces of reading TeX: comments, arguments, table columns."""

import re
from typing import Iterator, Optional

_COMMENT = re.compile(r"(?<!\\)(?:\\\\)*(%.*)")
_UNREAD = re.compile(
    r"\\begin\{(comment|verbatim\*?|lstlisting)\}.*?\\end\{\1\}"
    r"|\\verb\*?([^a-zA-Z\s*]).*?\2|\\iffalse(?![a-zA-Z@]).*?\\fi(?![a-zA-Z@])",
    re.S,
)


def _blank(text: str) -> str:
    """The same length and the same lines, and nothing to read."""
    return re.sub(r"[^\n]", " ", text)


def read_by_tex(text: str) -> str:
    """``text`` with comments and verbatim parts blanked; positions stay."""
    text = _COMMENT.sub(
        lambda m: m[0][: m.start(1) - m.start()] + _blank(m[1]), text
    )
    return _UNREAD.sub(lambda m: _blank(m[0]), text)


def group_end(text: str, at: int, pair: str = "{}") -> int:
    """The position behind the group that opens at ``at``; -1 without one."""
    if not text.startswith(pair[0], at):
        return -1
    depth, i = 0, at if pair == "{}" else at + 1
    while i < len(text):
        letter = text[i]
        if letter == "\\":
            i += 1
        elif letter == "{":
            depth += 1
        elif letter == "}":
            depth -= 1
            if depth <= 0:
                return i + 1 if depth == 0 and pair == "{}" else -1
        elif letter == pair[1] and depth == 0:
            return i + 1
        i += 1
    return -1


def skip_space(text: str, at: int) -> int:
    while at < len(text) and text[at] in " \t\n":
        at += 1
    return at


def option(text: str, at: int) -> tuple[str, int]:
    """The ``[...]`` at ``at`` (or nothing) and the position behind it."""
    start = skip_space(text, at)
    end = group_end(text, start, "[]")
    return (text[start + 1 : end - 1], end) if end > 0 else ("", at)


def argument(text: str, at: int) -> tuple[Optional[str], int, int]:
    """The ``{...}`` (or one command) at ``at``: text, its start, its end."""
    start = skip_space(text, at)
    end = group_end(text, start)
    if end > 0:
        return text[start + 1 : end - 1], start + 1, end
    command = re.compile(r"\\[a-zA-Z@]+").match(text, start)
    if command:
        return command[0], start, command.end()
    return None, at, at


def at_top(text: str, mark: str) -> Iterator[tuple[str, int]]:
    """The parts of ``text`` between ``mark``, outside braces, with positions."""
    depth, start, i = 0, 0, 0
    while i < len(text):
        if depth == 0 and text.startswith(mark, i):
            yield text[start:i], start
            i += len(mark)
            start = i
            continue
        if text[i] == "\\":
            i += 2
            continue
        depth += (text[i] == "{") - (text[i] == "}")
        i += 1
    yield text[start:], start


def settings(text: str) -> list[tuple[str, str]]:
    """``a=1, b={2}`` as pairs; a key alone is true."""
    pairs = []
    for part, _ in at_top(text, ","):
        key, equals, value = part.partition("=")
        value = value.strip()
        if value.startswith("{") and value.endswith("}"):
            value = value[1:-1].strip()
        if key.strip():
            pairs.append((key.strip(), value if equals else "true"))
    return pairs


def columns(spec: str, own: dict[str, str], depth: int = 0) -> list[Optional[str]]:
    """One entry per column: the settings of an ``S`` column, else None.

    ``own`` holds the column types the paper defines with ``\\newcolumntype``.
    """
    found: list[Optional[str]] = []
    i = 0
    while i < len(spec) and depth < 5 and len(found) < 500:
        letter = spec[i]
        i += 1
        if letter in "@!><":
            i = argument(spec, i)[2]
        elif letter == "*":
            times, _, i = argument(spec, i)
            inner, _, i = argument(spec, i)
            if (times or "").strip().isdigit() and inner:
                repeat = min(int(times), 500)
                found += columns(inner, own, depth + 1) * repeat
        elif letter == "S":
            given, i = option(spec, i)
            found.append(given)
        elif letter.isalpha():
            _, i = option(spec, i)
            while group_end(spec, skip_space(spec, i)) > 0:
                i = argument(spec, i)[2]
            inner = columns(own[letter], {}, depth + 1) if letter in own else [None]
            found += inner or [None]
    return found


#: A command in a cell with its option: \cmidrule(lr){2-3}, \\[2pt], \rowcolor{x}
_COMMAND = re.compile(r"\\(?:[a-zA-Z@]+\*?|.)(?:\s*\[[^\]]*\]|\([^)]*\))*")


def outside_groups(cell: str) -> str:
    """The cell without ``{...}`` and commands: what an ``S`` column reads."""
    kept, i = "", 0
    while i < len(cell):
        end = group_end(cell, i)
        if end > 0:
            kept, i = kept + "\0", end
            continue
        command = _COMMAND.match(cell, i)
        if command:
            sign = re.match(r"\\pm(?![a-zA-Z])", cell[i:])
            kept += sign[0] if sign else " "
            i += len(sign[0]) if sign else len(command[0])
            continue
        kept += " " if cell[i] in "${}~" else cell[i]
        i += 1
    return kept


__all__ = [
    "argument",
    "at_top",
    "columns",
    "group_end",
    "option",
    "outside_groups",
    "read_by_tex",
    "settings",
    "skip_space",
]

# EOF
