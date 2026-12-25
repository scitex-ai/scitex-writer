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

THE LEFT BAR. A figure that is a Clew claim is marked by a thin vertical bar
in its status colour, just left of the text column, spanning the graphic's
height (not a frame: a box around a figure reads as clumsy). The recorder
draws it, because it alone sees every graphic and where it landed:

* ``\label`` inside a float writes ``\v@figlabel{<first>}{<last>}{<label>}``:
  which graphics (by sequence number) that label names.
* From the previous pass's records it knows where graphic ``n`` sits, so it
  places the bar at the left edge of the text column (of the column the
  graphic is in, in a two-column layout) minus ``\clewfigbarsep``
  (default 1.5mm: inside the gap between line numbers, which end 10pt left
  of the text, and the text). ``\clewfigbarwidth`` (default 0.8pt) gives it
  about the ink per unit length of the wavy value underline (a ~0.4pt
  stroke on a wave about twice as long as the text it underlines). Both are
  ``\newdimen``s a preamble may define first to override them. The bar is
  drawn with zero width, so the graphic's box, and the box recorded for PDF
  readers, are unchanged. The bar spans the graphic only, not its caption:
  that is the box the claim is anchored to, so the PDF bar and a reader's
  bar (drawn from the anchors file) coincide, and it does not suggest the
  caption's prose was checked (its values carry their own marks).
* A table is marked the same way when it is an included graphic; a table
  typeset as a ``tabular`` has no recorded box, so it gets no bar.
* The claim is looked up as Clew emits it (``\clew@hex@<id>``, id sanitised
  to letters and digits), first under the figure's label (the id
  ``register_figure_claims.py`` gives it), then under the image's file stem
  (its figure id). Drawn only when Clew's markers are on.
* The graphic is wrapped in the claim's tooltip (status and source), so the
  figure itself is the hover/click area, and it carries the claim's
  ``clew-<id>`` destination like a marked value.
* Every placed graphic also records ``\v@figbar{<n>}{<x sp>}``: the bar's
  centre line, whether or not one is drawn, so a reader can draw its own
  bar exactly where the PDF's would be (``bar_x`` in the anchors file).

The first pass has no positions and draws no bar; the compile's later passes
do.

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
\ifdefined\v@fig@seq\else\newcount\v@fig@seq\fi
\ifdefined\v@fig@box\else\newbox\v@fig@box\fi
\ifdefined\clewfigbarsep\else\newdimen\clewfigbarsep\clewfigbarsep=1.5mm\fi
\ifdefined\clewfigbarwidth\else\newdimen\clewfigbarwidth\clewfigbarwidth=0.8pt\fi
\ifdefined\v@fig@dx\else\newdimen\v@fig@dx\fi
\def\v@fig@start{0}%
%% Read back from the .aux: where graphic n sat, which label names it, and
%% the bar's x (only readers of the anchors file use the last).
\def\v@figpos#1#2#3#4#5#6#7#8{%
  \@ifundefined{v@fig@x@#2}{%
    \expandafter\gdef\csname v@fig@x@#2\endcsname{#4}%
    \expandafter\gdef\csname v@fig@pg@#2\endcsname{#3}}{}}
\def\v@figlabel#1#2#3{%
  \begingroup\count@=#1\relax
  \loop\ifnum\count@>#2\relax\else
    \expandafter\gdef\csname v@fig@label@\the\count@\endcsname{#3}%
    \advance\count@\@ne\repeat\endgroup}
\providecommand{\v@figbar}[2]{}
%% A float starts: the graphics it includes are numbered after this.
\g@addto@macro\@floatboxreset{\xdef\v@fig@start{\the\v@fig@seq}}
\def\v@fig@notelabel#1{%
  \@ifundefined{@captype}{}{\if@filesw\ifnum\v@fig@seq>\v@fig@start\relax
    \edef\v@fig@tmp{\noexpand\write\@auxout{\string\v@figlabel
      {\the\numexpr\v@fig@start+1\relax}{\the\v@fig@seq}{\detokenize{#1}}}}%
    \v@fig@tmp
  \fi\fi}}
\def\v@fig@labelopt[#1]#2{\v@fig@notelabel{#2}\v@fig@label@orig[#1]{#2}}
\def\v@fig@labelplain#1{\v@fig@notelabel{#1}\v@fig@label@orig{#1}}
\AtBeginDocument{%
  \let\v@fig@label@orig\label
  \protected\def\label{\@ifnextchar[\v@fig@labelopt\v@fig@labelplain}}
\ExplSyntaxOn
\cs_set_protected:Npn \vfigclaimkey #1#2 {
  \str_set:Nx \l_tmpa_str {#2}
  \regex_replace_all:nnN { [^a-zA-Z0-9] } {} \l_tmpa_str
  \tl_set:Nx #1 { \str_use:N \l_tmpa_str }
}
\ExplSyntaxOff
%% \v@fig@bar{n}{macro holding the file}: from the previous pass's position of graphic n,
%% record the bar's x and, when graphic n is a Clew claim and the markers are
%% on, draw the bar and wrap the graphic in the claim's tooltip.
\def\v@fig@bar#1#2{%
  \@ifundefined{v@fig@x@#1}{}{%
    \v@fig@dx=\dimexpr 1in+\hoffset+\oddsidemargin\relax
    \if@twoside
      \ifodd\csname v@fig@pg@#1\endcsname\relax\else
        \v@fig@dx=\dimexpr 1in+\hoffset+\evensidemargin\relax
      \fi
    \fi
    \if@twocolumn
      \ifdim\csname v@fig@x@#1\endcsname sp>\dimexpr\v@fig@dx+\textwidth/2\relax
        \advance\v@fig@dx\dimexpr(\textwidth+\columnsep)/2\relax
      \fi
    \fi
    \advance\v@fig@dx-\clewfigbarsep
    \edef\v@fig@tmp{\noexpand\write\@auxout{\string\v@figbar{#1}%
      {\number\dimexpr\v@fig@dx-\clewfigbarwidth/2\relax}}}%
    \v@fig@tmp
    \advance\v@fig@dx-\clewfigbarwidth
    \advance\v@fig@dx-\csname v@fig@x@#1\endcsname sp\relax
    \let\v@fig@key\@empty
    \@ifundefined{v@fig@label@#1}{}{%
      \edef\v@fig@raw{\csname v@fig@label@#1\endcsname}%
      \vfigclaimkey\v@fig@key{\v@fig@raw}%
      \@ifundefined{clew@hex@\v@fig@key}{\let\v@fig@key\@empty}{}}%
    \ifx\v@fig@key\@empty
      \edef\v@fig@raw{\detokenize\expandafter{#2}}%
      \filename@parse{\v@fig@raw}%
      \edef\v@fig@raw{\filename@base}%
      \vfigclaimkey\v@fig@key{\v@fig@raw}%
      \@ifundefined{clew@hex@\v@fig@key}{\let\v@fig@key\@empty}{}%
    \fi
    \expandafter\ifx\csname ifclewpresmarkers\endcsname\iftrue\else
      \let\v@fig@key\@empty
    \fi
    \ifx\v@fig@key\@empty\else
      \definecolor{clewFigVerdict}{HTML}{\csname clew@hex@\v@fig@key\endcsname}%
      \setbox\v@fig@box\hbox{%
        \rlap{\kern\v@fig@dx{\color{clewFigVerdict}\vrule\@width\clewfigbarwidth
          \@height\ht\v@fig@box\@depth\dp\v@fig@box}}%
        \v@fig@target
        \@ifundefined{__clew_tip:nn}{\copy\v@fig@box}{%
          \csname __clew_tip:nn\endcsname{\v@fig@key}{\copy\v@fig@box}}}%
    \fi}}
%% The claim's clew-<id> destination at its first graphic, as for a value.
\def\v@fig@target{%
  \ifdefined\hypertarget
    \@ifundefined{clew@anchored@\v@fig@key}{%
      \expandafter\global\expandafter\let
        \csname clew@anchored@\v@fig@key\endcsname\@empty
      \hypertarget{clew-\v@fig@raw}{}}{}%
  \fi}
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
  %% The icons of the badge, the credit and the footer are no figures
  %% (their macros hold the file); \v@fig@file is the file, expanded.
  \def\v@fig@notif#1{\ifdefined#1\edef\v@fig@tmp{#1}%
    \ifx\v@fig@tmp\v@fig@file\let\v@fig@keep\@empty\fi\fi}
  \def\Ginclude@graphics#1{%
    \setbox\v@fig@box\hbox{\v@fig@include{#1}}%
    \edef\v@fig@file{#1}\let\v@fig@keep\relax
    \v@fig@notif\clew@iconpath\v@fig@notif\clew@sigiconpath
    \v@fig@notif\ScitexWriterIcon
    \if@filesw\else\let\v@fig@keep\@empty\fi
    \ifx\v@fig@keep\relax
      \global\advance\v@fig@seq\@ne
      \edef\v@fig@rec{\write\@auxout{\string\v@figpos{\detokenize\expandafter{\v@fig@file}}%
        {\the\v@fig@seq}{\noexpand\v@fig@page}{\noexpand\v@fig@lastx}%
        {\noexpand\v@fig@lasty}{\the\wd\v@fig@box}{\the\ht\v@fig@box}%
        {\the\dp\v@fig@box}}}%
      \edef\v@fig@n{\the\v@fig@seq}%
      \hbox{\v@fig@savepos\v@fig@rec\v@fig@bar{\v@fig@n}{\v@fig@file}\box\v@fig@box}%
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
#: The left bar's centre line for graphic n (see "THE LEFT BAR").
_BAR = re.compile(r"\\v@figbar\{(?P<n>\d+)\}\{(?P<x>-?\d+)\}")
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
    """Placed graphics, in shipout order: ``[{file, page, bbox, bar_x?}, ...]``.

    ``bar_x`` (PDF points from the page's left edge) is the centre line of the
    graphic's left bar, where the PDF draws or would draw it; absent when the
    run recorded none (a first pass).
    """
    bars: dict = {}
    for match in _BAR.finditer(aux_text):
        bars.setdefault(match["n"], round(int(match["x"]) / SP_PER_BP, 2))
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
            record = {"file": match["file"].strip(), "page": int(match["page"])}
            record["bbox"] = box
            if match["n"] in bars:
                record["bar_x"] = bars[match["n"]]
            placed.append(record)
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
    return describe_image(image, project_root)


def describe_image(image: Path, project_root: Path) -> dict:
    """Identity of the graphic ``image`` names, which need not exist yet.

    :func:`describe_figure` for a file graphicx included; also used before
    the compile, for the ``jpg_for_compilation/<stem>.jpg`` a caption's
    figure WILL include (its source image and recipe already exist).
    """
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
        place = {"page": placed["page"], "bbox": placed["bbox"]}
        if "bar_x" in placed:
            place["bar_x"] = placed["bar_x"]
        figures.setdefault(figure_id, {**place, **entry})
    return figures


__all__ = [
    "RECORDER_TEX",
    "build_figures",
    "describe_figure",
    "describe_image",
    "find_recipe",
    "inject_recorder",
    "parse_records",
]

# EOF
