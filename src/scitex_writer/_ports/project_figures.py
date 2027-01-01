#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_ports/project_figures.py

"""Project figures — images the researcher made elsewhere in the project.

A writer workspace lives at ``<project>/.scitex/writer``. Figures are made
outside it: FigRecipe saves ``<name>.png`` + ``<name>.yaml`` in the directory
it is working in, an ``@stx.session`` script saves under ``scripts/*_out/``,
a template ships ``figures/``. The manuscript only compiles what sits in
``<doc>/contents/figures/caption_and_media/`` as ``NN_name.<ext>`` with a
matching ``NN_name.tex`` caption.

This module is the one bridge between the two:

* :func:`list_project_figures` finds compilable images anywhere in the
  project tree (outside hidden directories and the writer workspace), newest
  first, and says whether each one is already in the manuscript;
* :func:`add_project_figure` links one into ``caption_and_media`` under the
  next free figure number, writes a caption stub that records where the image
  came from, and returns the ``\\ref`` to insert. Adding the same source again
  re-links it and keeps its label instead of duplicating the figure.

The image is LINKED (a relative symlink), not copied: the manuscript stays
chained to the file the figure tool produced, which is the ecosystem's media
provenance convention (``check_media_provenance.py``: media in
``caption_and_media`` are symlinks to generated outputs), a figure re-made in
FigRecipe reaches the next compile without another insert, and the link stays
inside the project root, which is what a compile may read
(``_compile/_confine.py::confinement_root``).
"""

from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path
from typing import Iterator, Optional, Union

from scitex_sdk.file_versions import NO_FILE, FileChanged, save_below

from .._utils._tex_text import escape
from .._utils._workspace_files import WorkspaceFiles
from ..workspace_layout import WORKSPACE_RELPATH

PathLike = Union[str, Path]

__all__ = [
    "PROJECT_FIGURE_EXTS",
    "SOURCE_MARKER",
    "ProjectFigureError",
    "project_root_of",
    "list_project_figures",
    "add_project_figure",
]

# Raster formats the compile engine's figure pipeline turns into its JPG
# output. PDF is left out on purpose (a project tree is full of PDFs that are
# not figures: compiled manuscripts, papers), and so is SVG (the engine has no
# SVG conversion step; export a PNG from FigRecipe instead).
PROJECT_FIGURE_EXTS = (".png", ".jpg", ".jpeg", ".tif", ".tiff")

# The engine globs ``*.jpg`` / ``*.tif``; normalise the long spellings.
_EXT_ALIASES = {".jpeg": ".jpg", ".tiff": ".tif"}

RECIPE_EXTS = (".yaml", ".yml")

SOURCE_MARKER = "%% scitex-writer source:"
"""Caption comment naming the project-relative image a figure was added from."""

_SKIP_DIRS = frozenset(
    {"node_modules", "__pycache__", "site-packages", "venv", "env", "htmlcov"}
)
_DOC_DIRS = ("00_shared", "01_manuscript", "02_supplementary", "03_revision")
_DOC_MAP = {
    "manuscript": "01_manuscript",
    "supplementary": "02_supplementary",
    "revision": "03_revision",
}
_MAX_DEPTH = 8
_MAX_RESULTS = 200


class ProjectFigureError(ValueError):
    """A project figure request that cannot be honoured (bad path/format)."""


def project_root_of(workspace: PathLike) -> Path:
    """The project root that holds ``workspace``.

    ``<root>/.scitex/writer`` -> ``<root>``. A workspace that is not under
    ``.scitex/writer`` (a standalone clone of the writer template) is its own
    project root.
    """
    ws = Path(workspace)
    if tuple(ws.parts[-len(WORKSPACE_RELPATH.parts) :]) == WORKSPACE_RELPATH.parts:
        return ws.parents[len(WORKSPACE_RELPATH.parts) - 1]
    return ws


def _media_dir(doc_type: str) -> Path:
    """The document's media folder, relative to the workspace."""
    try:
        doc = _DOC_MAP[doc_type]
    except KeyError:
        raise ProjectFigureError(
            f"unknown doc_type {doc_type!r}; choose from {sorted(_DOC_MAP)}"
        ) from None
    return Path(doc) / "contents" / "figures" / "caption_and_media"


def _iter_images(root: Path, workspace: Path) -> Iterator[Path]:
    root_r = root.resolve()
    ws_r = workspace.resolve()
    standalone = ws_r == root_r
    for dirpath, dirnames, filenames in os.walk(root_r, followlinks=False):
        current = Path(dirpath)
        depth = len(current.relative_to(root_r).parts)
        keep = []
        for name in sorted(dirnames):
            if name.startswith(".") or name in _SKIP_DIRS:
                continue
            if standalone and depth == 0 and name in _DOC_DIRS:
                continue
            if (current / name).resolve() == ws_r:
                continue
            keep.append(name)
        dirnames[:] = keep if depth < _MAX_DEPTH else []
        for name in filenames:
            if name.startswith("."):
                continue
            path = current / name
            if path.suffix.lower() not in PROJECT_FIGURE_EXTS:
                continue
            if path.is_symlink() or not path.is_file():
                continue
            yield path


def _recipe_for(image: Path) -> Optional[Path]:
    for ext in RECIPE_EXTS:
        candidate = image.with_suffix(ext)
        if candidate.is_file():
            return candidate
    return None


def _added_sources(
    files: WorkspaceFiles, media_dir: Path
) -> dict[str, tuple[str, Optional[str]]]:
    """source relpath -> (caption stem, label) for figures added from the project."""
    found: dict[str, tuple[str, Optional[str]]] = {}
    for name, text in files.texts(media_dir, "*.tex", errors="ignore"):
        source = None
        for line in text.splitlines():
            if line.startswith(SOURCE_MARKER):
                source = line[len(SOURCE_MARKER) :].strip()
                break
        if not source:
            continue
        label = re.search(r"\\label\{([^}]+)\}", text)
        found[source] = (Path(name).stem, label.group(1) if label else None)
    return found


def list_project_figures(
    workspace: PathLike,
    project_root: Optional[PathLike] = None,
    doc_type: str = "manuscript",
) -> list[dict]:
    """Compilable images in the project, newest first.

    Parameters
    ----------
    workspace : str or Path
        The writer workspace (``<project>/.scitex/writer``).
    project_root : str or Path, optional
        The project root to search; default :func:`project_root_of`.
    doc_type : str
        Which document's figures to compare against (``manuscript``...).

    Returns
    -------
    list of dict
        ``path`` (project-relative, POSIX), ``name``, ``ext``, ``recipe``
        (project-relative FigRecipe YAML or None), ``mtime``, and ``label``
        (the manuscript label when already added, else None).
    """
    ws = Path(workspace)
    root = Path(project_root) if project_root is not None else project_root_of(ws)
    root_r = root.resolve()
    added = _added_sources(WorkspaceFiles(ws), _media_dir(doc_type))
    rows = []
    for image in _iter_images(root, ws):
        rel = image.relative_to(root_r).as_posix()
        recipe = _recipe_for(image)
        stem_label = added.get(rel)
        rows.append(
            {
                "path": rel,
                "name": image.stem,
                "ext": image.suffix.lower(),
                "recipe": recipe.relative_to(root_r).as_posix() if recipe else None,
                "mtime": image.stat().st_mtime,
                "label": stem_label[1] if stem_label else None,
                "figure": stem_label[0] if stem_label else None,
            }
        )
    rows.sort(key=lambda row: (-row["mtime"], row["path"]))
    return rows[:_MAX_RESULTS]


def _resolve_source(root: Path, source: str) -> Path:
    if not source or Path(source).is_absolute():
        raise ProjectFigureError("source must be a project-relative path")
    root_r = root.resolve()
    candidate = root_r / source
    if candidate.is_symlink():
        raise ProjectFigureError("source must not be a symbolic link")
    path = candidate.resolve()
    if not path.is_relative_to(root_r):
        raise ProjectFigureError("source must be inside this project")
    if any(part.startswith(".") for part in path.relative_to(root_r).parts):
        raise ProjectFigureError("source must not be inside a hidden directory")
    if path.suffix.lower() not in PROJECT_FIGURE_EXTS:
        raise ProjectFigureError(
            f"unsupported figure format {path.suffix!r}; "
            f"use one of {', '.join(PROJECT_FIGURE_EXTS)}"
        )
    if not path.is_file():
        raise ProjectFigureError(f"figure not found: {source}")
    return path


def _slug(stem: str) -> str:
    slug = re.sub(r"[^A-Za-z0-9]+", "_", stem).strip("_").lower()
    slug = re.sub(r"^[0-9]+_?", "", slug)  # the engine's own number goes first
    return slug or "figure"


def _next_number(folder: int) -> int:
    """The next free figure number in the open media folder."""
    numbers = [
        int(m.group(1))
        for name in os.listdir(folder)
        if (m := re.match(r"^([0-9]+)", name))
    ]
    return max(numbers, default=0) + 1


def _tex_escape(text: str) -> str:
    return re.sub(r"([\\{}_&%$#^~])", r"\\\1", text)


def _caption(
    name: str, title: str, source: str, recipe: Optional[str], written: str = ""
) -> str:
    if written:
        return (
            f"{SOURCE_MARKER} {source}\n"
            f"\\caption{{{escape(' '.join(written.split()))}}}\n"
            f"\\label{{fig:{name}}}\n"
        )
    origin = f"\\texttt{{{_tex_escape(source)}}}"
    if recipe:
        origin += f" (recipe \\texttt{{{_tex_escape(recipe)}}})"
    return (
        f"%% Edit this caption; the image links to the project file below.\n"
        f"{SOURCE_MARKER} {source}\n"
        f"\\caption{{\\textbf{{{_tex_escape(title)}.}}\\\\\n"
        f"\\smallskip\n"
        f"Replace with your figure legend. Image added from {origin}.\n"
        f"}}\n"
        f"\\label{{fig:{name}}}\n"
    )


def _clear_stem(folder: int, stem: str) -> None:
    """Remove every media file for ``stem`` except its caption.

    A stale engine-derived ``<stem>.jpg`` (or one under
    ``jpg_for_compilation/``) must not outlive the re-linked source image.
    """
    for below, _dirs, names, opened in os.fwalk(".", dir_fd=folder):
        for name in fnmatch.filter(names, f"{stem}.*"):
            if below == "." and name.endswith(".tex"):
                continue
            os.unlink(name, dir_fd=opened)


def add_project_figure(
    workspace: PathLike,
    source: str,
    project_root: Optional[PathLike] = None,
    doc_type: str = "manuscript",
    caption: str = "",
) -> dict:
    """Link a project image into the manuscript and return its reference.

    Parameters
    ----------
    workspace : str or Path
        The writer workspace.
    source : str
        Project-relative path of the image (as :func:`list_project_figures`
        returns it).
    project_root : str or Path, optional
        Default :func:`project_root_of` ``workspace``.
    doc_type : str
        Target document.
    caption : str
        The caption as plain text. Without one, a draft is made from the name
        of the file. A figure that was added before keeps the caption it has.

    Returns
    -------
    dict
        ``name`` (caption stem), ``label``, ``insert`` (``Figure~\\ref{...}``),
        ``caption_path`` / ``image_path`` (workspace-relative), ``source``
        and ``refreshed`` (True when the source had been added before).

    Raises
    ------
    ProjectFigureError
        The source is outside the project, hidden, a symlink, missing or not
        a compilable format.
    """
    ws = Path(workspace)
    root = Path(project_root) if project_root is not None else project_root_of(ws)
    image = _resolve_source(root, source)
    rel = image.relative_to(root.resolve()).as_posix()
    ws_r = ws.resolve()
    owned = [ws_r / name for name in _DOC_DIRS] if ws_r == root.resolve() else [ws_r]
    if any(image.is_relative_to(path) for path in owned):
        raise ProjectFigureError("source is already part of the writer documents")
    files = WorkspaceFiles(ws)
    media_dir = _media_dir(doc_type)
    ext = _EXT_ALIASES.get(image.suffix.lower(), image.suffix.lower())
    recipe = _recipe_for(image)
    recipe_rel = recipe.relative_to(root.resolve()).as_posix() if recipe else None

    place = Path(*files.place(media_dir))
    with files.draft_lock(media_dir, place), files.open_folder(media_dir) as folder:
        existing = _added_sources(files, media_dir).get(rel)
        if existing:
            name, label = existing
            _clear_stem(folder, name)
            refreshed = True
        else:
            title = image.stem.replace("_", " ").strip().capitalize() or "Figure"
            while True:
                name = f"{_next_number(folder):02d}_{_slug(image.stem)}"
                text = _caption(name, title, rel, recipe_rel, caption.strip())
                try:
                    save_below(folder, f"{name}.tex", text.encode(), expected=NO_FILE)
                    break
                except FileChanged:  # somebody took the name just now
                    continue
            label = f"fig:{name}"
            refreshed = False
        # Relative, so the link survives moving or cloning the whole project.
        os.symlink(os.path.relpath(image, place), f"{name}{ext}", dir_fd=folder)
    label = label or f"fig:{name}"
    return {
        "name": name,
        "label": label,
        "insert": f"Figure~\\ref{{{label}}}",
        "caption_path": (media_dir / f"{name}.tex").as_posix(),
        "image_path": (media_dir / f"{name}{ext}").as_posix(),
        "source": rel,
        "recipe": recipe_rel,
        "refreshed": refreshed,
    }


# EOF
