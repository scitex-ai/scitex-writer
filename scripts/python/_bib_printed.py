#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: ./scripts/python/_bib_printed.py
"""One work with two DOIs under one key: which one BibTeX prints.

A preprint and its journal version often have one cite key. The author's files
are not changed. BibTeX prints the first entry of a key in ``bibliography.bib``;
when that is not the one to print, a copy that holds the right one is made in
``00_shared/made_by_compile/``, at the paths ``\\bibliography`` names. The
engines (scripts/shell/modules/engines/, _utils/_latexmk.py) look there first.
"""

import shutil
from pathlib import Path
from typing import List, Set

from _bib_in_place import edited, put
from _bibtex_compat import format_entries, parse_entries

FOLDER = "made_by_compile"
_MARK = ".gitignore"  # keeps the copy out of the author's repository
_NOTE = "% Made by the compile, do not edit: your file is 00_shared/bib_files/{name}\n\n"


def untouched_keys(works: List[dict], in_file: List[dict]) -> Set[str]:
    """Keys (lower case) of such works that the author's file has already."""
    have = {str(e["ID"]).strip().lower() for e in in_file}
    return {str(w["key"]).strip().lower() for w in works} & have


def warning(work: dict) -> str:
    """What the author is told: key, files, DOIs, and which one is printed."""
    lines = [
        f'the key "{work["key"]}" has one paper with different DOIs '
        "(a preprint and its journal version?):"
    ]
    for number, (doi, file) in enumerate(work["versions"]):
        note = "  <- this one is printed" if number == work["printed"] else ""
        lines.append(f"    doi {doi}" + (f" (in {file})" if file else "") + note)
    lines.append(
        "  Your files are not changed. To end this warning, keep one of the "
        "entries, or give one another key."
    )
    return "\n".join(lines)


def _paths(output: Path) -> List[Path]:
    """The names under which a project's text may ask for ``output``."""
    project = output.parents[2]
    links = [p for p in project.glob("*/contents/*.bib") if p.resolve() == output]
    return [p.relative_to(project) for p in [output, *links]]


def put_printed(
    output: Path, text: str, wanted: List[dict], untouched: Set[str]
) -> None:
    """Make the copy BibTeX reads, or take away one that is not needed.

    ``text`` is the author's file ``output``; ``wanted`` has one entry for each
    key, the one to print.
    """
    output = Path(output).resolve()
    if output.parts[-3:-1] != ("00_shared", "bib_files"):
        return
    folder = output.parents[1] / FOLDER
    parsed = parse_entries(text)
    chosen = [e for e in wanted if e["ID"].lower() in untouched]
    now = [e for e in parsed if e["ID"].lower() in untouched]
    if {e["ID"].lower(): e for e in now} == {e["ID"].lower(): e for e in chosen} and (
        len(now) == len(chosen)
    ):
        if (folder / _MARK).is_file():
            shutil.rmtree(folder)
        return
    rest = [e for e in parsed if e["ID"].lower() not in untouched]
    copy = edited(text, parsed, rest + chosen) or format_entries(rest + chosen)
    folder.mkdir(exist_ok=True)
    (folder / _MARK).write_text("*\n", encoding="utf-8")
    copy = _NOTE.format(name=output.name) + copy
    for path in _paths(output):
        target = folder / path
        if target.is_file() and target.read_text(encoding="utf-8") == copy:
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        put(target, copy)


__all__ = ["FOLDER", "put_printed", "untouched_keys", "warning"]

# EOF
