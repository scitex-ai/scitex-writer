"""The comments people write beside the PDF of a paper. They stay with the paper.

One file below the paper, changed under a lock, so two who write at the same
moment both keep their words. It is no part of the paper: no file list, no
export and no git shows it.
"""

from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path
from typing import Callable, Optional
from uuid import uuid4

from scitex_sdk.file_versions import update_below
from scitex_sdk.files_below import read_below

from ._in_use import hide_from_git
from ._workspace_files import WorkspaceFiles

FOLDER = "runtime/.comments"
_FILE = f"{FOLDER}/comments.json"

TOOLS = frozenset({"highlight", "underline", "circle", "arrow", "box", "freehand"})
CATEGORIES = frozenset(
    {
        "highlight",
        "claim",
        "question",
        "issue",
        "citation-needed",
        "figure-check",
        "method-check",
    }
)
STATES = frozenset({"open", "addressed"})

#: The PDF a comment was drawn on: "manuscript", "manuscript.ja".
_PAPER = re.compile(r"[a-z]{1,30}(\.[A-Za-z0-9-]{1,35})?")

LETTERS = 10_000
POINTS = 2_000
IN_ONE_PAPER = 2_000
PAGES = 10_000
ANSWERS = 200


class NotYours(PermissionError):
    """The words of a comment belong to who wrote it."""


class TooMany(ValueError):
    """The paper has as many comments as it can hold."""


class Broken(ValueError):
    """The file is there and is no list of comments. It is left as it is."""


def _number(value) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError("a place in the PDF is a number")
    if not math.isfinite(value) or abs(value) > 1e6:
        raise ValueError("a place in the PDF is a number")
    return float(value)


def _page(value) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= PAGES:
        raise ValueError("a page is a number from 1")
    return value


def _numbers(value, names: tuple[str, ...]) -> dict:
    if not isinstance(value, dict):
        raise ValueError("needs " + ", ".join(names))
    return {name: _number(value.get(name)) for name in names}


def _one_of(value, known: frozenset, name: str) -> str:
    if not isinstance(value, str) or value not in known:
        raise ValueError(f"no such {name}")
    return value


def _text(value) -> str:
    if not isinstance(value, str) or len(value) > LETTERS:
        raise ValueError(f"a comment has at most {LETTERS} letters")
    return value


def _build(value) -> str:
    if not isinstance(value, str) or len(value) > 200:
        raise ValueError("no such PDF")
    return value


def _paper(value) -> str:
    if not isinstance(value, str) or not _PAPER.fullmatch(value):
        raise ValueError("no such paper")
    return value


def _checked(asked: dict) -> dict:
    """Only what is known goes into the file, in the shape the page reads."""
    page = _page(asked.get("page"))
    comment = {
        "paper": _paper(asked.get("paper")),
        "page": page,
        "anchor": {"page": page, **_numbers(asked.get("anchor"), ("pdfX", "pdfY"))},
        "tool": _one_of(asked.get("tool"), TOOLS, "tool"),
        "category": _one_of(asked.get("category"), CATEGORIES, "category"),
        "text": _text(asked.get("text", "")),
        "build": _build(asked.get("build", "")),
    }
    if asked.get("region") is not None:
        corners = _numbers(asked["region"], ("x0", "y0", "x1", "y1"))
        comment["region"] = {"page": page, **corners}
    path = asked.get("path")
    if path is not None:
        if not isinstance(path, list) or len(path) > POINTS:
            raise ValueError(f"a line has at most {POINTS} points")
        if not all(isinstance(point, list) and len(point) == 2 for point in path):
            raise ValueError("a point has two numbers")
        comment["path"] = [[_number(x), _number(y)] for x, y in path]
    return comment


def _answer(value) -> str:
    if not _text(value).strip():
        raise ValueError("an answer has words")
    return value


def _mark(value) -> str:
    if not isinstance(value, str) or len(value) > 64:
        raise ValueError("no such answer")
    return value


#: What can be changed later, and how it is checked.
_CHANGES: dict[str, Callable] = {
    "text": _text,
    "category": lambda value: _one_of(value, CATEGORIES, "category"),
    "status": lambda value: _one_of(value, STATES, "state"),
    "answer": _answer,
}
#: And by whom: these by everybody who may write, the others by who wrote the comment.
_BY_ALL = frozenset({"status", "answer"})


class Comments:
    """Of one paper. ``by`` is the account the server knows, never what was sent."""

    def __init__(self, files: WorkspaceFiles, clock: Callable[[], float] = time.time):
        self._paper: Path = files.workspace
        self._clock = clock

    def all(self) -> list[dict]:
        """The oldest first."""
        try:
            return _read(read_below(self._paper, _FILE))
        except FileNotFoundError:
            return []

    def add(self, asked: dict, by: str, agent: bool = False) -> dict:
        now = self._clock()
        new = {
            "id": uuid4().hex,
            **_checked(asked),
            "status": "open",
            "by": by,
            "agent": agent,
            "at": now,
            "changed_at": now,
        }

        def change(comments: list[dict]) -> None:
            if len(comments) >= IN_ONE_PAPER:
                raise TooMany(f"a paper has at most {IN_ONE_PAPER} comments")
            comments.append(new)

        self._change(change)
        return new

    def edit(self, number: str, asked: dict, by: str, agent: bool = False) -> dict:
        """An ``answer`` comes to those there are, once for each ``mark`` of who sent it.

        Raises ``LookupError`` when somebody has deleted the comment meanwhile.
        """
        new = {name: _CHANGES[name](asked[name]) for name in _CHANGES if name in asked}
        if not new:
            raise ValueError("nothing to change")
        words, changed = new.pop("answer", None), {}
        mark = _mark(asked.get("mark", ""))

        def change(comments: list[dict]) -> None:
            comment = _find(comments, number)
            if comment["by"] != by and not set(new) <= _BY_ALL:
                raise NotYours(number)
            now = self._clock()
            if words is not None:
                answers = comment.setdefault("answers", [])
                # The site took it and its reply was lost: the same comes again.
                # Without a mark only the last one can tell.
                last = {name: answers[-1][name] for name in ("by", "text")} if answers else {}
                if mark:
                    again = any((one["by"], one.get("mark")) == (by, mark) for one in answers)
                else:
                    again = last == {"by": by, "text": words}
                if not again:
                    if len(answers) >= ANSWERS:
                        raise TooMany(f"a comment has at most {ANSWERS} answers")
                    said = {"by": by, "agent": agent, "at": now, "text": words}
                    answers.append({**said, "mark": mark} if mark else said)
            comment.update(new, changed_at=now)
            changed.update(comment)

        self._change(change)
        return changed

    def remove(self, number: str, by: str) -> None:
        """What others answered stays: then only the words of ``by`` go."""

        def change(comments: list[dict]) -> None:
            comment = _find(comments, number)
            if comment["by"] != by:
                raise NotYours(number)
            others = [one for one in comment.get("answers", []) if one["by"] != by]
            if others:
                comment.update(text="", answers=others, changed_at=self._clock())
            else:
                comments.remove(comment)

        self._change(change)

    def _change(self, change: Callable[[list[dict]], None]) -> None:
        def write(old: Optional[bytes]) -> bytes:
            comments = _read(old) if old is not None else []
            change(comments)
            said = {"comments": comments}
            return json.dumps(said, ensure_ascii=False, indent=1).encode()

        hide_from_git(self._paper, FOLDER)
        update_below(self._paper, _FILE, write, parents=True)


def _find(comments: list[dict], number: str) -> dict:
    for comment in comments:
        if comment["id"] == number:
            return comment
    raise LookupError(number)


def _read(data: bytes) -> list[dict]:
    try:
        comments = json.loads(data)["comments"]
        if all(isinstance(one["id"] + one["by"], str) for one in comments):
            return list(comments)
    except (ValueError, TypeError, KeyError, RecursionError):
        pass
    raise Broken("the comments of this paper cannot be read")
