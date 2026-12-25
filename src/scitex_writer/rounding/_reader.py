#!/usr/bin/env python3
# File: src/scitex_writer/rounding/_reader.py

r"""Walk through a paper as LaTeX does and note how each number is printed.

Groups, ``\sisetup``, ``\input``, the options of one number and the paper's own
commands count, so a number is judged by the settings that hold where it
stands. Only files inside the project are read; nothing is written or started.
"""

import os
import re
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Callable, Optional

from ._number import Rounding, comma, in_cell, plain, printed
from ._tex import (
    argument,
    at_top,
    columns,
    group_end,
    option,
    outside_groups,
    read_by_tex,
    settings,
)

#: The line of the template from 1.0.0 to 2.61, exactly as it was shipped.
OLD_LINE = r"\sisetup{round-mode=figures,round-precision=3}"
_OLD = settings(OLD_LINE[9:-1])

#: ``missing``: a named file that is not there (also those a compile makes);
#: ``not_utf8``: read all the same, other bytes than UTF-8 are lost.
NOT_READ = ("missing", "outside", "too_large", "too_many", "no_access", "not_utf8")

_LARGEST = 4_000_000
_MOST_FILES = 3000
_MOST_LETTERS = 10_000_000
_DEEPEST = 40

#: Command -> how many arguments hold numbers, and what stands between numbers.
_COMMANDS = {
    "num": (1, None), "SI": (1, None), "qty": (1, None), "tablenum": (1, None),
    "numlist": (1, ";"), "SIlist": (1, ";"), "qtylist": (1, ";"), "ang": (1, ";"),
    "numrange": (2, None), "SIrange": (2, None), "qtyrange": (2, None),
    "numproduct": (1, "x"), "qtyproduct": (1, "x"),
}  # fmt: skip
_COMPLEX = {"complexnum", "complexqty"}
_TABLES = {"tabular": 0, "tabular*": 1, "tabularx": 1, "tabulary": 1,
           "xltabular": 1, "longtable": 0, "array": 0, "supertabular": 0}  # fmt: skip

_STEP = re.compile(r"\\(?P<name>[a-zA-Z@]+\*?)|\\.|(?P<brace>[{}])", re.S)
_DEFINES = re.compile(r"(?:re)?newcommand\*?|providecommand\*?|DeclareRobustCommand\*?")
_BY_US = re.compile(r"\\(?:" + "|".join([*_COMMANDS, *_COMPLEX, "sisetup"]) + r")(?![a-zA-Z@])")
_PLACES = re.compile(r"contents/(tables|figures)/compiled/")


@dataclass(frozen=True)
class _State:
    rule: Rounding = Rounding()
    #: Who chose the kind of rounding and the number of figures.
    mode_by_author: bool = False
    precision_by_author: bool = False
    #: The template's line was read before.
    old_line: bool = False
    #: The author said how a comma is read or printed.
    comma_by_author: bool = False
    comma_ignored: bool = False

    @property
    def relies(self) -> bool:
        """One of the two is the author's, the other the template's."""
        return (
            self.old_line
            and self.rule.mode in ("figures", "places")
            and self.mode_by_author != self.precision_by_author
        )

    def after(self, given: str, by_author: bool) -> "_State":
        """The state after these settings of ``\\sisetup`` or an option."""
        state = self
        for key, value in settings(given):
            rule = state.rule
            if key == "round-mode":
                rule = replace(rule, mode=value)
                state = replace(state, mode_by_author=by_author)
            elif key == "round-precision" and re.fullmatch(r"-?\d{1,3}", value):
                rule = replace(rule, precision=int(value))
                state = replace(state, precision_by_author=by_author)
            elif key == "round-pad":
                rule = replace(rule, pad=value == "true")
            elif key == "round-half":
                rule = replace(rule, even=value == "even")
            elif key == "parse-numbers":
                rule = replace(rule, parse=value == "true")
            elif key in ("input-ignore", "input-decimal-markers"):
                state = replace(state, comma_by_author=True)
                if key == "input-ignore":
                    state = replace(state, comma_ignored="," in value)
            elif key == "output-decimal-marker":
                state = replace(state, comma_by_author="," in value)
            state = replace(state, rule=rule)
        return state


class Reader:
    """Collects ``numbers``: every number the template's line rounds."""

    def __init__(self, root: Path, inside: Path):
        self.root, self.inside = root, inside
        self.numbers: list[dict] = []
        #: Places where the author chose the figures and relies on the
        #: template's line for the rounding itself.
        self.relying: list[dict] = []
        self.unread: list[dict] = []
        #: Numbers such as 1,234, and whether the paper has decimal commas.
        self.thousands: list[dict] = []
        self.decimal_commas = False
        self.old_line: list[str] = []
        self.documents: list[str] = []
        #: Why a file was not read, or not as it is: kind -> files.
        self.not_read: dict[str, set] = {kind: set() for kind in NOT_READ}
        self._seen: set = set()
        self._left = _MOST_LETTERS
        self._texts: dict[Path, Optional[str]] = {}

    # -- files ----------------------------------------------------------------

    def file(self, path: Path) -> Optional[Path]:
        """The real file behind ``path`` when it lies inside the project."""
        try:
            real = path.resolve()
            held = real.is_relative_to(self.inside)
            if not held:
                # Only a link leads out; "../x" of a wrong folder does not count.
                if path.is_symlink() or path.parent.resolve() != real.parent:
                    self.not_read["outside"].add(path)
                return None
            if not real.is_file():
                return None
            if real.stat().st_size > _LARGEST:
                self.not_read["too_large"].add(real)
                return None
        except (OSError, RuntimeError, ValueError):
            self.not_read["no_access"].add(path)
            return None
        return real

    def text(self, real: Path) -> str:
        if real not in self._texts:
            if len(self._texts) >= _MOST_FILES:
                self.not_read["too_many"].add(real)
                return ""
            try:
                held = real.read_bytes().decode("utf-8")
            except UnicodeDecodeError as wrong:
                self.not_read["not_utf8"].add(real)
                held = wrong.object.decode("utf-8", errors="replace")
            except OSError:
                self.not_read["no_access"].add(real)
                return ""
            self._texts[real] = held if real.suffix == ".csv" else read_by_tex(held)
        return self._texts[real] or ""

    def name(self, real: Path) -> str:
        for top in (self.root, self.inside):
            if real.is_relative_to(top):
                return real.relative_to(top).as_posix()
        return real.name

    def document(self, folder: str) -> None:
        """Read ``<folder>/base.tex`` and all it inputs."""
        base = self.file(self.root / folder / "base.tex")
        if base is None:
            return
        self.documents.append(self.name(base))
        self._own: dict[str, tuple[int, Optional[str], str]] = {}
        self._columns: dict[str, str] = {}
        self._stack = [_State()]
        self._open: list[Path] = []
        self._ended = False
        self._folder = folder
        self._read_file(base)

    def _read_file(self, real: Path) -> None:
        if real in self._open or len(self._open) >= _DEEPEST:
            return
        self._open.append(real)
        text = self.text(real)
        self._read(text, lambda at: (real, text.count("\n", 0, at) + 1), 0)
        self._open.pop()

    def _input(self, name: str) -> None:
        name = name.strip().strip('"')
        if not name or "\\" in name or "#" in name:
            return
        there = False
        for folder in (self.root, self.root / self._folder, self._open[-1].parent):
            for ending in (".tex", ""):
                path = folder / f"{name}{ending}"
                real = self.file(path)
                if real:
                    return self._read_file(real)
                there = there or os.path.lexists(path)
        # Not compiled yet: the numbers stand in the files it is made from.
        found = _PLACES.search(f"{name}.tex")
        if found:
            stem = Path(name).name.removesuffix(".tex")
            for real in self._media(found[1]):
                if stem in ("FINAL", real.stem):
                    self._read_file(real)
        elif not there:
            self.not_read["missing"].add(name)

    @property
    def files_read(self) -> int:
        return len(self._texts)

    def _media(self, kind: str) -> list[Path]:
        folder = self.root / self._folder / "contents" / kind / "caption_and_media"
        try:
            names = sorted(folder.iterdir()) if folder.is_dir() else []
        except OSError:
            names = []
        files = [self.file(n) for n in names if n.suffix in (".tex", ".csv")]
        return [real for real in files if real]

    # -- text -----------------------------------------------------------------

    def _read(self, text: str, where: Callable, depth: int) -> None:
        """Follow ``text``; ``where`` gives file and line of a position."""
        # Commands and files that call one another twice grow without end.
        self._left -= len(text) + 1
        if self._left < 0:
            self.not_read["too_many"].add("text")
            return
        at, floor = 0, len(self._stack)
        while not self._ended and depth < 12:
            step = _STEP.search(text, at)
            if not step:
                break
            at = step.end()
            name = step["name"]
            if step["brace"] == "{" or name in ("begingroup", "bgroup"):
                self._stack.append(self._stack[-1])
            elif step["brace"] == "}" or name in ("endgroup", "egroup"):
                if len(self._stack) > 1:
                    self._stack.pop()
            elif name:
                at = self._command(name, text, at, step.start(), where, depth)
        if depth:
            del self._stack[floor:]

    def _command(self, name, text, at, start, where, depth) -> int:
        if name in ("begin", "end"):
            return self._environment(name, text, at, where)
        if name == "sisetup":
            given, _, end = argument(text, at)
            self._setup(given or "", where(start))
            return end
        if name in _COMMANDS or name in _COMPLEX:
            return self._numbers(name, text, at, start, where)
        if name in ("input", "include"):
            given, _, end = argument(text, at)
            if given is None:
                bare = re.compile(r"\s*([^\s{}\\]+)").match(text, at)
                given, end = (bare[1], bare.end()) if bare else ("", at)
            self._input(given)
            return end
        if name in ("InputIfFileExists", "IfFileExists"):
            given, _, end = argument(text, at)
            there = self.file(self.root / (given or "\0"))
            there = there or self.file(self._open[-1].parent / (given or "\0"))
            if there and name.startswith("Input"):
                self._read_file(there)
            _, _, yes = argument(text, end)
            no = argument(text, yes)[2]
            # Only one of the two is read by LaTeX: blank the other.
            begin, stop = (end, yes) if there else (yes, no)
            self._read(text[begin:stop].strip()[1:-1], lambda _: where(begin), depth + 1)
            return no
        if _DEFINES.fullmatch(name) or name in ("def", "gdef", "newcolumntype"):
            return self._define(name, text, at)
        if name in self._own:
            return self._expand(name, text, at, start, where, depth)
        return at

    def _setup(self, given: str, place) -> None:
        real, line = place
        template = settings(given) == _OLD and real.name == "packages.tex"
        if template and self.name(real) not in self.old_line:
            self.old_line.append(self.name(real))
        self._stack[-1] = self._stack[-1].after(given, by_author=not template)
        if template:
            self._stack[-1] = replace(self._stack[-1], old_line=True)
        self._relies(rf"\sisetup{{{given}}}", given, self._stack[-1], place)

    def _relies(self, written: str, given: str, state: _State, place) -> None:
        if state.relies and re.search(r"round-(?:mode|precision)", given):
            entry = self._entry(written, place)
            if entry not in self.relying:
                self.relying.append(entry)

    def _environment(self, kind: str, text: str, at: int, where) -> int:
        given, _, end = argument(text, at)
        if given == "document":
            if kind == "end":
                self._ended = True
            else:
                own = self.file(self.root / "00_shared" / "preamble.tex")
                if own:
                    self._read_file(own)
            return end
        if kind == "end":
            if len(self._stack) > 1:
                self._stack.pop()
            return end
        self._stack.append(self._stack[-1])
        if given in _TABLES:
            for _ in range(_TABLES[given]):
                end = argument(text, end)[2]
            _, end = option(text, end)
            spec, _, end = argument(text, end)
            stop = self._table_end(text, given, end)
            kinds = columns(spec or "", self._columns)
            for kind in filter(None, kinds):
                state = self._stack[-1].after(kind, by_author=True)
                self._relies(f"S[{kind}]", kind, state, where(at))
            if stop > 0 and any(kind is not None for kind in kinds):
                self._cells(text[end:stop], end, kinds, where)
        return end

    @staticmethod
    def _table_end(text: str, name: str, at: int) -> int:
        depth = 1
        for mark in re.compile(rf"\\(begin|end)\{{{re.escape(name)}\}}").finditer(text, at):
            depth += 1 if mark[1] == "begin" else -1
            if depth == 0:
                return mark.start()
        return -1

    def _cells(self, body: str, begin: int, kinds, where) -> None:
        """The bare numbers of the ``S`` columns; commands are read later."""
        # A table inside a cell is a table of its own.
        body = re.sub(
            r"\\begin\{(tabular\*?)\}.*?\\end\{\1\}",
            lambda m: re.sub(r"[^\n]", " ", m[0]), body, flags=re.S,
        )  # fmt: skip
        row_start = 0
        for end in [*re.finditer(r"\\\\|\\tabularnewline", body), None]:
            row = body[row_start : end.start() if end else len(body)]
            column = 0
            for cell, offset in at_top(row, "&"):
                here = kinds
                wide = re.search(r"\\multicolumn\s*", cell)
                if wide:
                    count, _, after = argument(cell, wide.end())
                    spec, _, after = argument(cell, after)
                    inner, _, _ = argument(cell, after)
                    kind = (columns(spec or "", self._columns) or [None])[0]
                    here, cell = {column: kind}, inner or ""
                    step = int(count) if (count or "").strip().isdigit() else 1
                    kind = here[column]
                else:
                    step, kind = 1, kinds[column] if column < len(kinds) else None
                column += step
                if kind is None or _BY_US.search(cell):
                    continue
                number = in_cell(outside_groups(cell))
                if number:
                    state = self._stack[-1].after(kind, by_author=True)
                    lead = len(cell) - len(cell.lstrip())
                    place = where(begin + row_start + offset + lead)
                    self._note(number, number, state, place, "S")
            row_start = end.end() if end else len(body)

    # -- numbers --------------------------------------------------------------

    def _numbers(self, name: str, text: str, at: int, start: int, where) -> int:
        given, at = option(text, at)
        state = self._stack[-1].after(given, by_author=True)
        self._relies(f"\\{name}[{given}]", given, state, where(start))
        count, between = _COMMANDS.get(name, (1, None))
        for _ in range(count):
            inner, begin, end = argument(text, at)
            if inner is None:
                break
            at = end
            raw = text[start:end]
            if name in _COMPLEX:
                parts = re.findall(r"[+-]?\s*[\d.,]+(?:[eE][+-]?\d+)?", inner)
            else:
                parts = inner.split(between) if between else [inner]
            for part in parts:
                if part.strip():
                    self._note(part.strip(), raw, state, where(begin), f"\\{name}")
        return at

    def _entry(self, written: str, place) -> dict:
        real, line = place
        return {"file": self.name(real), "line": line, "written": written}

    def _note(self, written: str, raw: str, state: _State, place, command) -> None:
        if "#" in written or not state.rule.parse:
            return
        value = self._resolve(written)
        if state.comma_ignored:
            value = value.replace(",", "")
        entry = self._entry(written, self._source(place, raw))
        entry["command"] = command
        key = (*place, raw, written)
        if key in self._seen:
            return
        self._seen.add(key)
        result = printed(value, state.rule)
        kind = comma(value)
        self.decimal_commas = self.decimal_commas or kind == "decimal"
        if kind == "thousands" and not state.comma_by_author:
            shown = result[0] if result else None
            self.thousands.append({**entry, "printed": shown})
        by_author = state.mode_by_author or state.precision_by_author
        if by_author or state.rule.mode not in ("figures", "places"):
            return
        if result is None:
            if kind != "thousands" and re.search(r"\d|\\", value):
                self.unread.append(entry)
        elif result[0] != plain(value):
            self.numbers.append({**entry, "printed": result[0], "changed": result[1]})

    def _source(self, place, raw: str):
        """For a compiled table or legend: the line of the author's own file."""
        real, line = place
        kind = _PLACES.search(real.as_posix())
        if not kind:
            return place
        files = self._media(kind[1])
        files.sort(key=lambda path: path.stem != real.stem)
        whole = re.compile(rf"(?<![\d.]){re.escape(raw)}(?![\d.]*\d)")
        for path in files:
            found = whole.search(self.text(path))
            if found:
                return path, self.text(path).count("\n", 0, found.start()) + 1
        return place

    # -- the paper's own commands -----------------------------------------------

    def _define(self, name: str, text: str, at: int) -> int:
        if name in ("def", "gdef"):
            head = re.compile(r"\s*\\([a-zA-Z@]+)([^{}]*)").match(text, at)
            if not head:
                return at
            body, _, end = argument(text, head.end())
            marks = re.fullmatch(r"(?:#\d)*\s*", head[2])
            if body is not None and marks:
                self._own[head[1]] = (head[2].count("#"), None, body)
            return end
        called, _, at = argument(text, at)
        count, at = option(text, at)
        start, first = at, None
        given, at = option(text, at)
        first = given if at != start else None
        body, _, end = argument(text, at)
        if name == "newcolumntype":
            self._columns[(called or "").strip()] = body or ""
        elif called and body is not None:
            known = called.strip().lstrip("\\")
            if not (name.startswith("provide") and known in self._own):
                self._own[known] = (int(count) if count.isdigit() else 0, first, body)
        return end

    def _reaches_a_number(self, body: str) -> bool:
        seen, bodies = set(), [body]
        while bodies:
            body = bodies.pop()
            if _BY_US.search(body):
                return True
            names = set(re.findall(r"\\([a-zA-Z@]+)", body)) & self._own.keys()
            bodies += [self._own[name][2] for name in names - seen]
            seen |= names
        return False

    def _expand(self, name, text, at, start, where, depth) -> int:
        count, first, body = self._own[name]
        if not self._reaches_a_number(body):
            return at
        given = []
        if first is not None:
            value, after = option(text, at)
            given.append(value if after != at else first)
            at = after
        while len(given) < count:
            value, _, at = argument(text, at)
            given.append(value or "")
        for number, value in enumerate(given, 1):
            body = body.replace(f"#{number}", value)
        if len(body) < 100_000:
            self._read(body, lambda _: where(start), depth + 1)
        return at

    def _resolve(self, written: str) -> str:
        r"""``\nMice`` as the number the paper gives it."""
        for _ in range(5):
            name = re.search(r"\\([a-zA-Z@]+)", written)
            if not name or name[1] not in self._own or self._own[name[1]][0]:
                break
            written = written[: name.start()] + self._own[name[1]][2] + (
                written[name.end() :].removeprefix("{}")
            )
        return written


__all__ = ["NOT_READ", "OLD_LINE", "Reader"]

# EOF
