#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_project_images.py

r"""Pictures a text names by their path from the project's main folder.

A writer project has two folders: the project itself, where an author puts
``figures/leaf.pdf``, and the writer folder ``<project>/.scitex/writer``, where
LaTeX runs. ``\includegraphics{figures/leaf.pdf}`` means the first, LaTeX looks
in the second, and a confined LaTeX may not go up. So the compile puts a link
to the picture into the writer folder, and names that.

Standard library only: the engine's scripts load this file by its path
(``scripts/python/_project_pictures.py``).
"""

from __future__ import annotations

import os
import re
import shutil
from pathlib import Path, PurePosixPath
from typing import Iterator, NamedTuple, Optional

__all__ = [
    "PICTURE_ENDINGS",
    "Picture",
    "link_project_pictures",
    "pictures",
    "project_of",
    "spellings",
]

#: What LaTeX tries, in its order, for a name without an ending.
PICTURE_ENDINGS = (".pdf", ".png", ".jpg", ".jpeg")

_WRITER_FOLDER = (".scitex", "writer")
_PICTURE = re.compile(
    r"\\(?:includegraphics|includepdf)\*?\s*(?:\[[^\]]*\]\s*)*\{([^{}]*)\}"
)
_COMMENT = re.compile(r"(?<!\\)((?:\\\\)*)(%[^\n]*)")


class Picture(NamedTuple):
    """A picture's name as written, and where in the text it stands."""

    name: str
    start: int
    end: int


def pictures(text: str) -> Iterator[Picture]:
    """The pictures ``text`` includes. Not those in comments, not computed names."""
    masked = _COMMENT.sub(lambda m: m[1] + " " * len(m[2]), text)
    for match in _PICTURE.finditer(masked):
        written = match[1]
        name = written.strip().strip('"')
        if not name or "\\" in name or "#" in name or "\x00" in name:
            continue
        path = PurePosixPath(name)
        if not path.is_absolute() and ".." not in path.parts:
            yield Picture(name, *match.span(1))


def spellings(name: str) -> list:
    """The file names LaTeX tries for ``name``."""
    written = [name] if PurePosixPath(name).suffix else []
    return written + [name + ending for ending in PICTURE_ENDINGS]


def project_of(workspace: Path) -> Optional[Path]:
    """The project folder around ``workspace``; ``None`` when it is the same."""
    if tuple(workspace.parts[-2:]) == _WRITER_FOLDER:
        return workspace.parents[1]
    return None


def _there(folder: Path, name: str) -> Optional[str]:
    return next((s for s in spellings(name) if (folder / s).is_file()), None)


def link_project_pictures(text: str, workspace: Path, folder: str, refuse) -> str:
    """``text`` with every picture of the project folder named by a link to it.

    ``folder``, below ``workspace``, holds the links and is made anew. A
    picture the writer folder has itself stays as it is, and so does one that
    is nowhere: LaTeX says which. ``refuse(path)`` is true for a picture that
    may not be read.
    """
    workspace = workspace.resolve()
    links = workspace / folder
    if links.is_dir() and not links.is_symlink():
        shutil.rmtree(links)
    project = project_of(workspace)
    if project is None:
        return text
    pieces, at = [], 0
    for picture in pictures(text):
        found = _there(project, picture.name)
        if found is None or _there(workspace, picture.name) or refuse(project / found):
            continue
        link = links / found
        if not link.is_symlink():
            link.parent.mkdir(parents=True, exist_ok=True)
            link.symlink_to(os.path.relpath(project / found, link.parent.resolve()))
        pieces += [text[at : picture.start], f"{folder}/{PurePosixPath(found)}"]
        at = picture.end
    return "".join(pieces) + text[at:]


# EOF
