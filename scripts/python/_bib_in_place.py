#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: ./scripts/python/_bib_in_place.py
"""Put merged entries into the author's .bib without rewriting the rest.

``bibliography.bib`` is the author's file and the output of the merge. Writing
it anew from the parsed entries lost every comment, @string and the order of
the entries. Here only what the merge changed is changed: an entry that got new
fields, a repeated entry, and new entries at the end.
"""

import os
import re
import shutil
import tempfile
from pathlib import Path
from typing import Collection, List, Optional, Tuple

from _bibtex_compat import format_entries, parse_entries

_NOT_AN_ENTRY = ("comment", "string", "preamble")
_CLOSING = {"{": "}", "(": ")"}


def _entry_blocks(text: str) -> Optional[List[Tuple[int, int, str]]]:
    """(start, end, cite key) of every entry; None when a brace is not closed."""
    blocks, at = [], 0
    while True:
        head = re.compile(r"@\s*(\w+)\s*([{(])").search(text, at)
        if head is None:
            return blocks
        depth, end = 0, None
        closing = _CLOSING[head[2]]
        for i in range(head.end(), len(text)):
            if depth == 0 and text[i] == closing:
                end = i + 1
                break
            depth += (text[i] == "{") - (text[i] == "}")
        if end is None:
            return None
        if head[1].lower() not in _NOT_AN_ENTRY:
            key = text[head.end() : end - 1].split(",", 1)[0].strip()
            blocks.append((head.start(), end, key))
        at = end


def _changed(block: str, old: dict, new: dict) -> str:
    """``block`` (which reads ``old``) made to read ``new``."""
    added = {k: v for k, v in new.items() if k not in old}
    body = block[:-1].rstrip()
    kept = all(new.get(k) == v for k, v in old.items())
    if not kept or "%" in body.rsplit("\n", 1)[-1]:
        return format_entries([new]).rstrip("\n")
    lines = ",\n".join(f"  {k} = {{{added[k]}}}" for k in sorted(added))
    return f"{body.rstrip(',')},\n{lines}\n{block[-1]}"


def _key(entry: dict) -> str:
    return str(entry.get("ID", "")).strip().lower()


def edited(
    text: str,
    parsed: List[dict],
    wanted: List[dict],
    untouched: Collection[str] = (),
) -> Optional[str]:
    """``text`` (whose entries are ``parsed``) holding exactly ``wanted``.

    Entries whose key (in lower case) is in ``untouched`` stay as they are.
    None when the file cannot be edited with certainty.
    """
    blocks = _entry_blocks(text)
    if blocks is None or sorted(b[2] for b in blocks) != sorted(
        str(e.get("ID", "")).strip() for e in parsed
    ):
        return None
    have: dict = {}
    for entry in parsed:
        have.setdefault(_key(entry), []).append(entry)
    wanted = [e for e in wanted if _key(e) not in untouched]
    todo = {_key(e): e for e in wanted}

    out, at = [], 0
    for start, end, key in blocks:
        out.append(text[at:start])
        at = end
        if key.lower() in untouched:
            out.append(text[start:end])
            continue
        new = todo.pop(key.lower(), None)
        if new is None:  # a repeated entry: its fields are in the first one
            at += len(text[end:]) - len(text[end:].lstrip())
            continue
        old = have[key.lower()][0]
        block = text[start:end]
        out.append(block if old == new else _changed(block, old, new))
    out.append(text[at:])
    result = "".join(out)
    if todo:
        result = result.rstrip("\n")
        result += ("\n\n" if result else "") + format_entries(list(todo.values()))

    try:
        reread = parse_entries(result)
    except Exception:  # noqa: BLE001 - then the file is not edited
        return None
    wanted = wanted + [e for e in parsed if _key(e) in untouched]
    ordered = sorted(wanted, key=lambda e: str(e.get("ID", "")))
    return result if sorted(reread, key=lambda e: e["ID"]) == ordered else None


def keep_copy(path: Path) -> Path:
    """Save ``path`` beside itself under a free name and return that name."""
    number, copy = 1, path.with_name(path.name + ".before-merge")
    while copy.exists():
        number += 1
        copy = path.with_name(f"{path.name}.before-merge-{number}")
    copy.write_bytes(path.read_bytes())
    return copy


def line_end(path: Path) -> str:
    """The line end most lines of ``path`` have; ``\\n`` for a new file."""
    data = path.read_bytes() if path.is_file() else b""
    windows = data.count(b"\r\n")
    return "\r\n" if windows > data.count(b"\n") - windows else "\n"


def put(path: Path, text: str) -> None:
    """Replace ``path`` in one step, with its line ends and its rights.

    A compile that is stopped leaves the old file or the new one, never a part.
    A link stays a link.
    """
    real = path.resolve()
    end = line_end(real)
    handle, name = tempfile.mkstemp(prefix=f".{real.name}.", suffix=".tmp", dir=real.parent)
    try:
        with os.fdopen(handle, "w", encoding="utf-8", newline=end) as file:
            file.write(text)
            file.flush()
            os.fsync(file.fileno())
        if real.exists():
            shutil.copymode(real, name)
        else:
            mask = os.umask(0)
            os.umask(mask)
            os.chmod(name, 0o666 & ~mask)
        os.replace(name, real)
    except BaseException:
        Path(name).unlink(missing_ok=True)
        raise


__all__ = ["edited", "keep_copy", "line_end", "put"]

# EOF
