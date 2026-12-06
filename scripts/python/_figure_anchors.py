#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — imported by compile_tex_structure.py and emit_claim_anchors.py;
# runs from the INSTALLED scitex-writer package, never copied into a project.
# File: scripts/python/_figure_anchors.py
r"""Where each figure is printed in the PDF, keyed by its figure id.

WHY. A PDF reader that frames figures (scitex-live-paper) needs, per figure,
the page and the box the graphic occupies, under an id that also names the
figure elsewhere. figrecipe records an id for every figure it saves (``id:``
in the recipe written beside the image); that is the figure id here. A figure
not made with figrecipe is keyed by its image file stem, and also names its
``source_image`` (the real file behind the included copy) when there is one.

HOW. The flattener injects :data:`RECORDER_TEX` before ``\begin{document}``,
so every workspace gets it whatever its template version. It wraps graphics'
``\Ginclude@graphics`` (the one internal every ``\includegraphics`` reaches)
so that, when the page is shipped out, each included graphic writes to the
``.aux`` where its box sits::

    \v@figpos{<file as given>}{<n>}{<page>}{<x sp>}{<y sp>}{<wd>}{<ht>}{<dp>}

x/y are the box's left edge on its baseline, in scaled points from the
bottom-left page corner; wd/ht/dp are the box dimensions (``pt``). Engines
without a savepos primitive, and ``\nofiles`` runs, record nothing.

:func:`build_figures` turns the records into ``figures`` entries of the
``pdf-anchors.json`` contract (scitex-live-paper ``pdf-anchors.schema.json``).
"""

from __future__ import annotations

import os
import re
from pathlib import Path

#: Scaled points per PDF point (bp).
SP_PER_BP = 65536 * 72.27 / 72

#: Image extensions graphicx tries for a file named without one.
GRAPHIC_EXTENSIONS = (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg", ".tif", ".tiff")
#: Recipe files figrecipe writes beside an image.
RECIPE_SUFFIXES = (".yaml", ".yml")

RECORDER_SENTINEL = "%% scitex-writer: figure positions for PDF readers "

#: Preamble block injected before \begin{document} (single #: top level).
RECORDER_TEX = (
    RECORDER_SENTINEL
    + "-" * 20
    + r"""
\makeatletter
\providecommand{\v@figpos}[8]{}
\ifdefined\v@fig@seq\else\newcount\v@fig@seq\fi
\ifdefined\v@fig@box\else\newbox\v@fig@box\fi
\ifdefined\pdfsavepos
  \let\v@fig@savepos\pdfsavepos
  \def\v@fig@lastx{\the\pdflastxpos}\def\v@fig@lasty{\the\pdflastypos}%
\else\ifdefined\savepos
  \let\v@fig@savepos\savepos
  \def\v@fig@lastx{\the\lastxpos}\def\v@fig@lasty{\the\lastypos}%
\fi\fi
\ifdefined\ReadonlyShipoutCounter
  \def\v@fig@page{\the\ReadonlyShipoutCounter}%
\else
  \def\v@fig@page{\the\c@page}%
\fi
\ifdefined\v@fig@savepos\ifdefined\Ginclude@graphics
  \let\v@fig@include\Ginclude@graphics
  \def\Ginclude@graphics#1{%
    \setbox\v@fig@box\hbox{\v@fig@include{#1}}%
    \if@filesw
      \global\advance\v@fig@seq\@ne
      \edef\v@fig@rec{\write\@auxout{\string\v@figpos{\detokenize{#1}}%
        {\the\v@fig@seq}{\noexpand\v@fig@page}{\noexpand\v@fig@lastx}%
        {\noexpand\v@fig@lasty}{\the\wd\v@fig@box}{\the\ht\v@fig@box}%
        {\the\dp\v@fig@box}}}%
      \hbox{\v@fig@savepos\v@fig@rec\box\v@fig@box}%
    \else
      \box\v@fig@box
    \fi}
\fi\fi
\makeatother
"""
)

_BEGIN_DOCUMENT = re.compile(r"(?m)^[ \t]*\\begin\{document\}")

_RECORD = re.compile(
    r"\\v@figpos\{(?P<file>[^{}]*)\}\{(?P<n>\d+)\}\{(?P<page>\d+)\}"
    r"\{(?P<x>-?\d+)\}\{(?P<y>-?\d+)\}"
    r"\{(?P<wd>-?[\d.]+)pt\}\{(?P<ht>-?[\d.]+)pt\}\{(?P<dp>-?[\d.]+)pt\}"
)
_RECIPE_ID = re.compile(r"(?m)^id:[ \t]*['\"]?([^'\"\s#]+)")
_RECIPE_MARK = re.compile(r"(?m)^figrecipe:")
_CLEW_TRACKED = re.compile(r"(?m)^[ \t]+clew_tracked:[ \t]*true\b")
_LABEL = re.compile(r"\\label\{(fig:[^{}]+)\}")


def inject_recorder(content: str) -> str:
    """``content`` with :data:`RECORDER_TEX` before the real ``\\begin{document}``.

    Idempotent, and a no-op for a document without ``\\begin{document}``.
    """
    if RECORDER_SENTINEL in content:
        return content
    match = _BEGIN_DOCUMENT.search(content)
    if match is None:
        return content
    return content[: match.start()] + RECORDER_TEX + content[match.start() :]


def _pt_to_bp(value: str) -> float:
    return float(value) * 72 / 72.27


def parse_records(aux_text: str) -> list:
    """Placed graphics, in shipout order: ``[{file, page, bbox}, ...]``."""
    placed, seen = [], set()
    for match in _RECORD.finditer(aux_text):
        if match["n"] in seen:  # a copied box: the first record is the original
            continue
        seen.add(match["n"])
        x = int(match["x"]) / SP_PER_BP
        y = int(match["y"]) / SP_PER_BP
        wd, ht, dp = (_pt_to_bp(match[k]) for k in ("wd", "ht", "dp"))
        box = [round(v, 2) for v in (x, y - dp, x + wd, y + ht)]
        if box[0] < box[2] and box[1] < box[3]:
            placed.append(
                {"file": match["file"].strip(), "page": int(match["page"]), "bbox": box}
            )
    return placed


def _included_image(ref: str, project_root: Path) -> Path | None:
    """The file graphicx included for ``ref`` (tried with its extensions)."""
    base = (project_root / ref) if not Path(ref).is_absolute() else Path(ref)
    for candidate in (
        base,
        *(base.with_name(base.name + ext) for ext in GRAPHIC_EXTENSIONS),
    ):
        if candidate.is_file():
            return candidate
    return None


def _source_candidates(image: Path) -> list:
    """Images the included file may have been made from, nearest first.

    The included file itself (and, through a symbolic link, its target), and
    for scitex-writer's converted copies (``jpg_for_compilation/<stem>.jpg``)
    every ``<stem>.*`` source in the media directory above it.
    """
    found = [image, image.resolve()]
    if image.parent.name == "jpg_for_compilation":
        media = image.parent.parent
        for path in sorted(media.glob(f"{image.stem}.*")):
            if path.suffix.lower() not in RECIPE_SUFFIXES + (".tex",):
                found += [path, path.resolve()]
    unique = []
    for path in found:
        if path not in unique:
            unique.append(path)
    return unique


def produced_image(image: Path) -> Path | None:
    """The real file a run may have written for the included ``image``.

    The first of :func:`_source_candidates`, symbolic links resolved, that is
    not scitex-writer's own converted copy (``jpg_for_compilation/``): for a
    figure linked into the media directory, the file its producing script
    saved. ``None`` when only the converted copy exists.
    """
    for candidate in _source_candidates(image):
        real = candidate.resolve()
        if real.parent.name != "jpg_for_compilation" and real.is_file():
            return real
    return None


def find_recipe(image: Path) -> tuple:
    """``(recipe, source_image, text)`` of the figrecipe recipe behind ``image``.

    ``(None, None, None)`` when no figrecipe recipe sits beside it or its source.
    """
    for source in _source_candidates(image):
        for suffix in RECIPE_SUFFIXES:
            recipe = source.with_suffix(suffix)
            if not recipe.is_file():
                continue
            try:
                text = recipe.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            if _RECIPE_MARK.search(text) and _RECIPE_ID.search(text):
                return recipe, source, text
    return None, None, None


def _relative(path: Path, project_root: Path) -> str:
    """``path`` relative to ``project_root`` (``../`` allowed), never absolute.

    The anchors file travels with the PDF into a published bundle, so a host
    path must never appear in it. A writer workspace nested in its project
    (``<project>/.scitex/writer``) reaches the project's figures as
    ``../../scripts/...``. Only the file name is kept when no relative path
    exists (another drive).
    """
    plain = Path(os.path.abspath(path)), Path(os.path.abspath(project_root))
    if plain[0].is_relative_to(plain[1]):
        return plain[0].relative_to(plain[1]).as_posix()
    try:
        return Path(os.path.relpath(path.resolve(), project_root.resolve())).as_posix()
    except ValueError:
        return path.name


def _caption_label(image: Path) -> str | None:
    """``fig:<name>`` of a scitex-writer figure (its caption file, else the stem)."""
    if image.parent.name != "jpg_for_compilation":
        return None
    caption = image.parent.parent / f"{image.stem}.tex"
    try:
        found = _LABEL.search(caption.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        found = None
    return found.group(1) if found else f"fig:{image.stem}"


def describe_figure(ref: str, project_root: Path) -> dict:
    """Identity of an included graphic: ``id`` and where it came from."""
    image = _included_image(ref, project_root)
    if image is None:
        return {"id": Path(ref).stem, "image": ref, "figrecipe": False}
    recipe, source, text = find_recipe(image)
    entry = {"image": _relative(image, project_root)}
    label = _caption_label(image)
    if label:
        entry["label"] = label
    if recipe is None:
        # No recipe: the figure is keyed by its stem. Its source image is
        # still named, so a figure saved by a recorded run through any writer
        # (``stx.io.save``, a composed and cropped image) can be linked to
        # that run, the way a figrecipe figure is.
        source = produced_image(image)
        if source is not None:
            entry["source_image"] = _relative(source, project_root)
        return {"id": image.stem, **entry, "figrecipe": False}
    return {
        "id": _RECIPE_ID.search(text).group(1),
        **entry,
        "source_image": _relative(source, project_root),
        "recipe": _relative(recipe, project_root),
        "figrecipe": True,
        "clew_tracked": bool(_CLEW_TRACKED.search(text)),
    }


def build_figures(aux_text: str, project_root: Path) -> dict:
    """``{figure_id: {page, bbox, image, ...}}``: each figure's first placement.

    A figure included twice keeps its first placement in shipout order. A
    multi-panel figure included as several graphics is keyed per graphic.
    """
    figures: dict = {}
    for placed in parse_records(aux_text):
        entry = describe_figure(placed["file"], project_root)
        figure_id = entry.pop("id")
        figures.setdefault(
            figure_id, {"page": placed["page"], "bbox": placed["bbox"], **entry}
        )
    return figures


__all__ = [
    "RECORDER_TEX",
    "build_figures",
    "describe_figure",
    "find_recipe",
    "inject_recorder",
    "parse_records",
]

# EOF
