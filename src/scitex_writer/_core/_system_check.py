#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_core/_system_check.py

"""What this machine lacks to make a PDF, found by looking.

``_system_deps`` declares the packages an image installs. This module looks at
the machine the compile runs on: the programs, the TeX files and the fonts,
wherever they come from (apt, TeX Live, the TeX container).

:func:`missing_parts` is the one result. The editor's banner, the refusal
before a compile, ``scitex-writer check-deps`` and the answers of the CLI and
MCP compile tools all show its words. A part that the paper does not use is
not reported, and neither is one that only makes the result nicer.
"""

from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import time
from dataclasses import asdict, dataclass
from functools import lru_cache
from pathlib import Path
from typing import Optional

PDF = "pdf"
LETTERS = "letters"

#: Printed one per line by the machine that compiles; read by :func:`_look`.
_LOOK = r"""
for p in xelatex pdflatex bibtex; do command -v $p >/dev/null 2>&1 && echo "has $p"; done
for f in fontspec.sty xeCJK.sty ctexhook.sty; do
  [ -n "$(kpsewhich $f 2>/dev/null)" ] && echo "has $f"; done
if command -v fc-list >/dev/null 2>&1; then echo "has fc-list"
  fc-list : family 2>/dev/null | tr ',' '\n' | sed 's/^ */font /'; fi
echo done
"""
LOOK_TIMEOUT_SECONDS = 20
LOOK_AGAIN_SECONDS = 300.0

_looked: dict[tuple, tuple[float, Optional[frozenset]]] = {}


@dataclass(frozen=True)
class MissingPart:
    """One thing this machine cannot do, and what would let it."""

    key: str
    language: str
    missing: tuple[str, ...]
    packages: tuple[str, ...]
    message: str

    def to_dict(self) -> dict:
        return {
            **asdict(self),
            "missing": list(self.missing),
            "packages": list(self.packages),
        }


def _letters():
    """``scripts/python/_cjk_text.py``: the rule the compile itself uses.

    ``None`` when the engine lacks it: the engine then says what it lacks.
    """
    from ..workspace_layout import package_scripts_dir

    path = Path(package_scripts_dir()) / "python" / "_cjk_text.py"
    return _loaded(path) if path.is_file() else None


@lru_cache(maxsize=4)
def _loaded(path: Path):
    spec = importlib.util.spec_from_file_location("_writer_cjk_text", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _tex_command(environ) -> Optional[list]:
    """How the compile starts a TeX program here; ``None`` when it cannot."""
    from .._utils._latexmk import LatexmkUnavailableError, resolve_latexmk_command

    try:
        return resolve_latexmk_command(Path.home(), environ=environ)[:-1]
    except LatexmkUnavailableError:
        return None


def _look(environ) -> Optional[frozenset]:
    """Programs, TeX files and fonts where the compile runs.

    ``None`` when they cannot be known (no TeX, or no answer in time).
    """
    prefix = _tex_command(environ)
    if prefix is None:
        return None
    key = (tuple(prefix), environ.get("PATH", ""))
    known = _looked.get(key)
    if known and time.monotonic() - known[0] < LOOK_AGAIN_SECONDS:
        return known[1]
    try:
        answer = subprocess.run(
            [*prefix, "sh", "-c", _LOOK],
            capture_output=True,
            encoding="utf-8",
            errors="replace",
            timeout=LOOK_TIMEOUT_SECONDS,
            env=dict(environ),
        ).stdout.splitlines()
    except (OSError, subprocess.TimeoutExpired):
        answer = []
    found = frozenset(answer) if "done" in answer else None
    _looked[key] = (time.monotonic(), found)
    return found


def letters_in(text: str) -> Optional[str]:
    """The language whose letters ``text`` prints (``ja``, ...), or ``None``.

    ``None`` too for a text that brings its own packages for them.
    """
    rule = _letters()
    if rule is None:
        return None
    printed = rule.visible(text)
    if not rule.CJK.search(printed) or rule.own_set_up(printed):
        return None
    return rule.language_of(printed)


def paper_text(workspace: Path, doc_type: Optional[str] = None) -> str:
    """The text a compile of ``doc_type`` (default: any document) prints."""
    from .._dataclasses.config import DOC_TYPE_DIRS
    from .._utils._workspace_files import UNREADABLE, WorkspaceFiles

    files = WorkspaceFiles(workspace)
    folders = [DOC_TYPE_DIRS[doc_type]] if doc_type else DOC_TYPE_DIRS.values()
    parts = []
    for folder in ["00_shared", "00_shared/latex_styles"] + [
        f"{name}/contents{below}"
        for name in folders
        for below in ("", "/figures/caption_and_media", "/tables/caption_and_media")
    ]:
        try:
            names = files.names(folder, "*.tex")
        except UNREADABLE:
            continue
        for name in names:
            try:
                parts.append(files.read_text(f"{folder}/{name}", errors="replace"))
            except UNREADABLE:
                continue
    text = "\n".join(parts)
    rule = _letters()
    if rule is None:
        return text
    references, _ = rule.printed_references(
        f"{text}\n\\bibliography{{00_shared/bib_files/bibliography}}", Path(workspace)
    )
    return f"{text}\n{references}"


def _missing_letters(language: str, found: frozenset) -> Optional[MissingPart]:
    rule = _letters()
    missing = [
        name for name in ("xelatex", "fontspec.sty") if f"has {name}" not in found
    ]
    fonts = rule.FONTS[language][0]
    # Without fc-list the fonts are unknown; the compile itself then decides.
    if "has fc-list" in found and not any(f"font {font}" in found for font in fonts):
        missing.append(f"a font ({fonts[0]})")
    if not missing:
        return None
    name = rule.NAMES[language]
    return MissingPart(
        key=LETTERS,
        language=language,
        missing=tuple(missing),
        packages=("texlive-xetex", "texlive-latex-recommended", "fonts-noto-cjk"),
        message=(
            f"{name} packages are missing on this server, so a paper with {name} "
            "letters cannot be made into a PDF here. Your text is safe. "
            f"Missing: {', '.join(missing)}"
        ),
    )


def missing_parts(text: str = "", environ=None) -> list[MissingPart]:
    """What a compile of ``text`` needs and this machine does not have."""
    environ = os.environ if environ is None else environ
    language = letters_in(text)
    if _tex_command(environ) is None:
        path = environ.get("PATH", "")
        # The engine can also use tectonic, or load TeX as a cluster module.
        elsewhere = (
            shutil.which("tectonic", path=path)
            or shutil.which("pdflatex", path=path)
            or environ.get("MODULESHOME")
            or environ.get("LMOD_CMD")
        )
        if elsewhere:
            return []
        return [
            MissingPart(
                key=PDF,
                language="",
                missing=("latexmk", "pdflatex"),
                packages=("latexmk", "texlive-latex-extra", "texlive-publishers"),
                message=(
                    "LaTeX is missing on this server, so no PDF can be made here. "
                    "Your text is safe. Missing: latexmk, pdflatex"
                ),
            )
        ]
    if language is None:
        return []
    found = _look(environ)
    part = _missing_letters(language, found) if found is not None else None
    return [part] if part else []


def missing_for_paper(workspace: Path, doc_type: Optional[str] = None) -> list:
    """:func:`missing_parts` for the paper in ``workspace``."""
    return missing_parts(paper_text(Path(workspace), doc_type))


__all__ = [
    "LETTERS",
    "PDF",
    "MissingPart",
    "letters_in",
    "missing_for_paper",
    "missing_parts",
    "paper_text",
]

# EOF
