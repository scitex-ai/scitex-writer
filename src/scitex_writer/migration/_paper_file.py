#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_paper_file.py

"""Which files can be brought in as a paper, and one door to read them.

``PAPER_SUFFIXES`` is public: a host asks it before it offers "import this
paper" beside a file. ZIP and Word files are read with the standard library
alone, so both are there in every installation, and asking costs nothing.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from typing import BinaryIO, Optional

from ._paper import MAX_TEXT, Paper, read_paper
from ._parsing import read_tex
from ._word_paper import read_word_paper
from ._zip_files import MAX_FILES, MAX_ZIP_BYTES, ZipRefused, unpack

__all__ = ["PAPER_SUFFIXES", "looks_like_paper", "read_paper_file"]

#: Files that hold a whole paper: a LaTeX folder as a ZIP, a Word document.
PAPER_SUFFIXES = (".zip", ".docx")

#: Also accepted when somebody chooses it. Not in the list above, because
#: most .tex files of a project are parts of a paper.
SINGLE_TEX = ".tex"


def paper_suffix(name: str) -> str:
    """The suffix of ``name``, in lower case. Refuses a file of another kind."""
    suffix = Path(name).suffix.lower()
    if suffix not in (*PAPER_SUFFIXES, SINGLE_TEX):
        kinds = f"{', '.join(PAPER_SUFFIXES)} or {SINGLE_TEX}"
        raise ZipRefused("paper_type", kinds=kinds)
    return suffix


def read_paper_file(
    source: BinaryIO, name: str, folder: Path, beside: Optional[Path] = None
) -> Paper:
    """The paper in the open file ``source``, unpacked below the empty ``folder``.

    ``name`` says which kind it is; ``beside`` is the project it goes into.
    Raises :class:`ZipRefused`.
    """
    suffix = paper_suffix(name)
    size = source.seek(0, 2)
    source.seek(0)
    if size > MAX_ZIP_BYTES:
        raise ZipRefused("zip_too_large", limit=MAX_ZIP_BYTES // (1024 * 1024))
    if suffix == ".docx":
        return read_word_paper(source, folder, Path(name).name)
    if suffix == ".zip":
        return read_paper(unpack(source, folder), beside)
    if size > 4 * MAX_TEXT:
        raise ZipRefused("text_too_large")
    Path(folder, "main.tex").write_bytes(source.read())
    return read_paper(folder, beside)


def looks_like_paper(path: Path) -> bool:
    """Whether a file of the project is worth offering, by a quick look."""
    suffix = path.suffix.lower()
    if path.name.startswith((".", "~$")) or not path.is_file():
        return False
    if suffix == ".docx":
        return True
    if suffix == SINGLE_TEX:
        return path.stat().st_size <= 4 * MAX_TEXT and "\\documentclass" in read_tex(path)
    if suffix != ".zip" or path.stat().st_size > MAX_ZIP_BYTES:
        return False
    try:
        with zipfile.ZipFile(path) as archive:
            names = archive.namelist()
    except (OSError, ValueError, zipfile.BadZipFile, NotImplementedError):
        return False
    return len(names) <= MAX_FILES and any(n.lower().endswith(".tex") for n in names)


# EOF
