#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# ROLE: engine — runs from the INSTALLED scitex-writer package against the
# project it is pointed at; it is never copied into a project.
# File: scripts/python/_engine_macros.py
# Purpose: Define the writer's own macros in every compiled document, whatever
#          the template version the project's style files were vendored from.

r"""The writer's own macros, guaranteed in every compile.

A project's ``00_shared/latex_styles`` is copied from the template when the
project is created and refreshed only by ``scitex-writer update-project``. A
macro the engine introduced later (``\noclaim``, 2.51.15; ``\sclaim``,
2.52.0) is therefore
undefined in an older project: its first use stops the compile with
"Undefined control sequence", in the full compile and in a section preview
alike, although the installed writer documents and expects it.

:func:`inject_engine_macros` adds the engine's definition of each macro in
:data:`ENGINE_MACROS` that the document's preamble does not define, just
before ``\begin{document}``. A project whose styles already define it is left
untouched, so a current project compiles exactly as before. Injected, not
templated -- the same approach as the build metadata and the figure recorder.
"""

import re
import sys
from pathlib import Path
from typing import Optional

#: (macro name, the engine file that defines it). Each file is a byte-identical
#: copy of the template's ``00_shared/latex_styles/<file>`` (a test enforces
#: it), kept under ``scripts/`` because the package ships ``scripts/`` and
#: never the template tree.
ENGINE_MACROS = (("noclaim", "noclaim.tex"), ("sclaim", "sclaim.tex"))

#: Where the engine keeps those files, relative to the engine root.
ENGINE_STYLE_RELDIR = Path("scripts") / "tex"

_BEGIN_DOCUMENT = re.compile(r"(?m)^[ \t]*\\begin\{document\}")
_COMMENT = re.compile(r"(?<!\\)%.*$", re.MULTILINE)
_DEFINERS = (
    r"(?:DeclareRobustCommand|newcommand|renewcommand|providecommand"
    r"|NewDocumentCommand|DeclareDocumentCommand|RenewDocumentCommand)"
)


def engine_style_dir() -> Path:
    """``scripts/tex`` of the engine this script belongs to."""
    return Path(__file__).resolve().parents[2] / ENGINE_STYLE_RELDIR


def defines(preamble: str, macro: str) -> bool:
    r"""True when ``preamble`` (comments ignored) defines ``\<macro>``."""
    text = _COMMENT.sub("", preamble)
    name = re.escape(macro) + r"(?![A-Za-z@])"
    return bool(
        re.search(_DEFINERS + r"\*?\s*\{?\s*\\" + name, text)
        or re.search(r"\\[gex]?def\s*\\" + name, text)
    )


def inject_engine_macros(content: str, style_dir: Optional[Path] = None) -> str:
    r"""``content`` with every missing :data:`ENGINE_MACROS` definition added.

    The definitions go just before ``\begin{document}``. A document without
    ``\begin{document}`` is returned unchanged. A definition file missing from
    the engine is reported on stderr and skipped (the compile then reports the
    undefined macro as before).
    """
    match = _BEGIN_DOCUMENT.search(content)
    if match is None:
        return content
    preamble = content[: match.start()]
    source_dir = style_dir or engine_style_dir()
    blocks = []
    for macro, filename in ENGINE_MACROS:
        if defines(preamble, macro):
            continue
        source = source_dir / filename
        if not source.is_file():
            print(
                f"WARN: writer macro \\{macro} is undefined in this project's "
                f"styles and the engine's definition is missing ({source})",
                file=sys.stderr,
            )
            continue
        blocks.append(
            f"%% Writer macro \\{macro}: injected by the engine (this project's "
            f"styles predate it; `scitex-writer update-project` vendors it)\n"
            + source.read_text(encoding="utf-8")
        )
    if not blocks:
        return content
    return preamble + "\n".join(blocks) + "\n" + content[match.start() :]


__all__ = [
    "ENGINE_MACROS",
    "defines",
    "engine_style_dir",
    "inject_engine_macros",
]

# EOF
