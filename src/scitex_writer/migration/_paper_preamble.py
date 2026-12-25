#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/migration/_paper_preamble.py

r"""What a paper's own text needs of its preamble.

The writer brings its own document class, layout and packages, so a paper's
preamble cannot be taken over as it is. Its text does need the commands and
the packages it uses: a missing ``\newcommand`` stops the PDF. Kept are
definitions and packages the writer does not load itself; page layout, fonts
and reference styles are left out, and named, so the author can be told.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Optional

from ._tex_scan import group_end, mask, option_end, with_argument

__all__ = ["Preamble", "read_preamble"]

#: Loaded by the writer's own styles (``00_shared/latex_styles``).
_LOADED = frozenset(
    "babel fontenc inputenc iftex xcolor color lineno amsmath amssymb amsthm "
    "amsfonts siunitx graphicx graphics tikz pgfplots pgfplotstable booktabs "
    "colortbl longtable supertabular tabularx xltabular array csvsimple makecell "
    "pdflscape lscape indentfirst calc titlesec caption natbib hyperref url "
    "pdfcomment xurl microtype accsupp bashful lipsum tcolorbox xr xr-hyper "
    "refcount soul lmodern ifpdf keyval etoolbox".split()
)

#: The writer decides these: page layout, fonts, and how references look.
_LAYOUT = frozenset(
    "geometry fancyhdr setspace parskip fullpage a4wide a4 times mathptmx mathpazo "
    "palatino helvet courier newtxtext newtxmath newtx txfonts pxfonts libertine "
    "libertinus kpfonts fourier fontspec unicode-math authblk abstract titling "
    "tocloft titletoc sectsty biblatex cite apacite chicago harvard jabbrv "
    "minitoc endfloat draftwatermark balance flushend stfloats nopageno cuted "
    "anyfontsize showframe layout minted auto-pst-pdf epstopdf".split()
)

#: ``\name`` followed by its arguments: definitions the text may use.
_KEPT = frozenset(
    "newcommand renewcommand providecommand DeclareRobustCommand "
    "DeclareMathOperator newenvironment renewenvironment newtheorem theoremstyle "
    "newcounter newcolumntype newif definecolor colorlet DeclareSIUnit sisetup "
    "usetikzlibrary usepgfplotslibrary pgfplotsset tikzset DeclarePairedDelimiter "
    "NewDocumentCommand RenewDocumentCommand ProvideDocumentCommand "
    "DeclareDocumentCommand newacronym newglossaryentry crefname Crefname lstset "
    "lstdefinestyle lstdefinelanguage DeclareUnicodeCharacter hyphenation "
    "newtcolorbox newmdenv def gdef edef xdef let".split()
)
_FRONT = frozenset(
    "title author date affil affiliation address institute email ead cortext "
    "fntext tnotetext keywords thanks maketitle makeatletter makeatother "
    "documentclass graphicspath bibliographystyle bibliography addbibresource "
    "NeedsTeXFormat ProvidesPackage RequirePackage usepackage input include "
    "endinput abstract".split()
)
#: These refuse a name that exists already; the paper's own meaning counts.
_REFUSE_KNOWN = frozenset("newcommand DeclareMathOperator NewDocumentCommand".split())

_NAME = re.compile(r"\\([A-Za-z@]+|.)", re.DOTALL)
_GAP = re.compile(r"[ \t]*\n?[ \t]*")
#: Conditionals say nothing an author would look for.
_CONDITION = re.compile(r"if.*|else|fi|or|relax|begin|end|newpage|clearpage")
_TARGET = re.compile(r"\s*(?:\{\s*)?(\\[A-Za-z@]+)")


@dataclass
class Preamble:
    """``tex`` for ``00_shared/preamble.tex``; ``left_out`` as written."""

    tex: str = ""
    left_out: list = field(default_factory=list)
    #: Style files of the ZIP that were read (their commands are in ``tex``).
    styles: list = field(default_factory=list)


def _arguments_end(masked: str, at: int) -> int:
    """Index after every ``*``, ``[..]``, ``{..}`` and ``\\name`` at ``at``."""
    if masked[at : at + 1] == "*":
        at += 1
    while True:
        gap = _GAP.match(masked, at).end()
        opened = masked[gap : gap + 1]
        if opened == "{":
            end = group_end(masked, gap)
        elif opened == "[":
            end = option_end(masked, gap)
        else:
            return at
        if end <= gap:
            return at
        at = end


def _definition_end(masked: str, name: str, at: int) -> int:
    r"""The end of ``\newcommand\x[1]{..}``, ``\def\x#1{..}``, ``\let\x=\y``."""
    if name in ("def", "gdef", "edef", "xdef"):
        opening = masked.find("{", at)
        end = group_end(masked, opening) if opening >= 0 else -1
        return end if end > 0 else at
    if name == "let":
        found = re.compile(r"\s*\\(?:[A-Za-z@]+|.)\s*=?\s*(?:\\(?:[A-Za-z@]+|.)|.)")
        match = found.match(masked, at)
        return match.end() if match else at
    if masked[at : at + 1] == "*":
        at += 1
    bare = re.compile(r"\s*\\[A-Za-z@]+").match(masked, at)
    return _arguments_end(masked, bare.end() if bare else at)


def _packages(option: str, names: str, result: Preamble, style_of, depth) -> list:
    pieces = []
    for name in filter(None, (one.strip() for one in names.split(","))):
        style = style_of(name)
        if style is not None and depth < 5:
            result.styles.append(f"{name}.sty")
            own = _pieces(style, result, style_of, depth + 1)
            if own:
                pieces += [r"\makeatletter", *own, r"\makeatother"]
        elif name in _LAYOUT:
            result.left_out.append(name)
        elif name == "siunitx":
            # The template rounds to three figures: 1234.5 would print as 1230.
            settings = ["round-mode=none", *filter(None, [option.strip("[]")])]
            pieces.append(rf"\sisetup{{{','.join(settings)}}}")
        elif name not in _LOADED:
            pieces.append(rf"\usepackage{option}{{{name}}}")
    return pieces


def _pieces(text: str, result: Preamble, style_of: Callable, depth: int = 0) -> list:
    masked = mask(text)
    pieces, at = [], 0
    while True:
        match = _NAME.search(masked, at)
        if match is None:
            return pieces
        name, at = match[1], match.end()
        if name in ("usepackage", "RequirePackage"):
            found = with_argument(masked, name, match.start(), at)
            if found is None:
                continue
            option = f"[{masked[slice(*found.option)]}]" if found.option else ""
            names = masked[slice(*found.argument)]
            pieces += _packages(option, names, result, style_of, depth)
            at = _arguments_end(masked, found.end)
            continue
        if name in _KEPT:
            end = _definition_end(masked, name, at)
            target = _TARGET.match(masked, at + (masked[at : at + 1] == "*"))
            if name in _REFUSE_KNOWN and target:
                pieces.append(rf"\let{target[1]}\relax")
            pieces.append(text[match.start() : end].strip())
        else:
            end = _arguments_end(masked, at)
            whole = " ".join(masked[match.start() : end].split())
            told = name not in _FRONT and not _CONDITION.fullmatch(name)
            if told and depth == 0 and len(name) > 1:
                result.left_out.append(whole if len(whole) <= 60 else f"\\{name}")
        at = max(at, end)


def read_preamble(text: str, style_of: Callable[[str], Optional[str]]) -> Preamble:
    r"""The part of the preamble ``text`` the paper's own text needs.

    ``style_of(name)`` is the text of the style file ``name.sty`` in the ZIP,
    or ``None``; its commands are read as if they stood in the preamble.
    """
    result = Preamble()
    pieces = _pieces(text, result, style_of)
    if pieces:
        body = "\n".join(pieces)
        if "@" in body and not body.startswith(r"\makeatletter"):
            body = f"\\makeatletter\n{body}\n\\makeatother"
        result.tex = body
    result.left_out = list(dict.fromkeys(result.left_out))
    return result


def style_reader(folder: Path, read: Callable[[Path], str]) -> Callable:
    """``style_of`` for the style files in ``folder``."""

    def style_of(name: str) -> Optional[str]:
        if not re.fullmatch(r"[\w./-]+", name) or ".." in name:
            return None
        path = folder / f"{name}.sty"
        return read(path) if path.is_file() else None

    return style_of


# EOF
