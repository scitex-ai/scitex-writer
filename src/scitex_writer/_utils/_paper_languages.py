#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The languages of a paper, and where the texts of each one are.

``config.yaml`` names them (``languages: {original: en, others: [ja]}``), and a
folder ``languages/ja/`` is one too. The original stays where it is; the folder
mirrors the texts that differ. A link in there is no text of the language: it
may lead to the original, and a translation saved through it would replace that.

``master: ai`` in the same line says that no person edits the original. People
write their own language, or the author's own version of the original's (its
folder is ``languages/en-x-author/``), and an agent carries that over.
"""

from __future__ import annotations

import os
import re
from pathlib import Path
from typing import Iterator

import yaml

from ._in_use import NO_PAPER_BELOW
from ._workspace_files import UNREADABLE, AccessError, WorkspaceFiles

FOLDER = "languages"
#: Behind a language: the version of it that the author writes. A private part of
#: a language tag (BCP 47): every other program still reads "English".
AUTHORS = "-x-author"
#: ja, pt-BR, zh-Hans, es-419, en-x-author. It becomes a folder name: nothing else is taken.
CODE = re.compile(r"[a-z]{2,3}(-[A-Z][a-z]{3})?(-([A-Z]{2}|[0-9]{3}))?(-x-author)?")
#: The texts of a paper are below these.
_TEXTS = ("00_shared", "01_manuscript", "02_supplementary", "03_revision")


class OriginalIsKept(Exception):
    """A person wanted to save into an original that only agents write."""

    def __init__(self, write_in: list[str]):
        super().__init__("Nobody edits the original of this paper by hand")
        self.write_in = write_in


def _is_code(name) -> bool:
    return isinstance(name, str) and bool(CODE.fullmatch(name))


def _named(files: WorkspaceFiles) -> dict:
    """What config.yaml says about the languages."""
    try:
        text = files.read_text("config.yaml", errors="replace", inside=files.workspace)
        config = yaml.safe_load(text)
    except (*UNREADABLE, yaml.YAMLError):
        config = None
    named = config.get("languages") if isinstance(config, dict) else None
    return named if isinstance(named, dict) else {}


def original_is_kept(files: WorkspaceFiles) -> bool:
    """Whether only agents write the original."""
    return _named(files).get("master") == "ai"


def papers_kept_below(folder: Path) -> Iterator[Path]:
    """The papers below ``folder`` whose original no person edits; follows no link.

    Raises:
        OSError: a folder could not be read, so nothing is known about it.
    """

    def stop(error: OSError) -> None:
        raise error

    for at, names, files in os.walk(folder, onerror=stop):
        names[:] = sorted(set(names) - NO_PAPER_BELOW)
        if "config.yaml" in files and original_is_kept(WorkspaceFiles(Path(at))):
            yield Path(at)
            names.clear()


def is_kept(files: WorkspaceFiles, path: str) -> bool:
    """Whether ``path`` leads to a text of an original that only agents write.

    Asked of the place it leads to: a detour or a link is the same text.
    """
    if not original_is_kept(files):
        return False
    try:
        folder, name = files.place(path, files.workspace)
        place = (folder / name).resolve().relative_to(Path(files.workspace).resolve())
    except (AccessError, ValueError):
        return False  # outside of the paper: the save itself refuses that
    return place.suffix == ".tex" and place.parts[0] in _TEXTS


def refuse_a_person(files: WorkspaceFiles, path: str) -> None:
    """Raises OriginalIsKept for a text no person saves."""
    if is_kept(files, path):
        raise OriginalIsKept(paper_languages(files)[1])


def paper_languages(files: WorkspaceFiles) -> tuple[str, list[str]]:
    """``(original, others)``: the named ones first, then those with a folder.

    What is no language code is left out. The author's own version of a kept
    original stands before all others.
    """
    named = _named(files)
    original = named.get("original")
    original = original if _is_code(original) else "en"
    others = named.get("others")
    others = [others] if isinstance(others, str) else others
    others = others if isinstance(others, list) else []
    codes = dict.fromkeys(code for code in others if _is_code(code))
    if named.get("master") == "ai":
        codes = {original.removesuffix(AUTHORS) + AUTHORS: None} | codes
    for name in files.names(FOLDER, "*"):
        if _is_code(name) and (files.workspace / FOLDER / name).is_dir():
            codes.setdefault(name)
    return original, [
        code for code in codes if code != original and is_own(files, in_language("", code))
    ]


def is_own(files: WorkspaceFiles, path: str) -> bool:
    """Whether no link stands anywhere on the way to ``path``."""
    place = files.workspace / path
    return place.resolve() == place


def has_text(text: str) -> bool:
    """Whether there is more than comments: else nothing is translated yet."""
    lines = (line.strip() for line in text.splitlines())
    return any(line and not line.startswith("%") for line in lines)


def in_language(path: str, language: str) -> str:
    """Where the text ``path`` of the original is in another language."""
    return f"{FOLDER}/{language}/{path}"


def without_language(path: str) -> tuple[str, str | None]:
    """``(path of the original, language)``; ``(path, None)`` for the original."""
    parts = path.split("/", 2)
    if len(parts) == 3 and parts[0] == FOLDER and _is_code(parts[1]):
        return parts[2], parts[1]
    return path, None


# EOF
